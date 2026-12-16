"""Deactivate securities by default. Their price and fundamentals history stays, so back-tests still see them.

Usage:
    python db/remove_securities.py RACE IWP          # deactivate: is_active = false, history kept
    python db/remove_securities.py --hard RACE IWP   # delete the security and every row that references it

Deleting removes history that back-tests need (survivorship bias). Use --hard only for entries that
were never real securities, such as duplicates or bad symbols.
"""
import sys
import psycopg

from dbconfig import TARGET

# Children first. Anything that references another child is listed before that child.
FIRST = [
    ("prediction_outcomes", "prediction_id IN (SELECT id FROM predictions WHERE security_id = ANY(%(ids)s))"),
    ("predictions", "security_id = ANY(%(ids)s)"),
    ("enrichment_job_items", "security_id = ANY(%(ids)s)"),
    ("debate_results", "security_id = ANY(%(ids)s)"),
    ("conviction_runs", "security_id = ANY(%(ids)s)"),
    ("quality_scores", "security_id = ANY(%(ids)s)"),
    ("fundamental_source_snapshots", "security_id = ANY(%(ids)s)"),
    ("earnings_events", "security_id = ANY(%(ids)s)"),
    ("screener_metrics", "security_id = ANY(%(ids)s)"),
    ("annual_financials", "security_id = ANY(%(ids)s)"),
    ("screener_fundamentals_yearly", "security_id = ANY(%(ids)s)"),
    ("screener_company_summary", "security_id = ANY(%(ids)s)"),
    ("pledge_disclosures", "security_id = ANY(%(ids)s)"),
    ("screener_top_ratios", "security_id = ANY(%(ids)s)"),
    ("screener_pages", "security_id = ANY(%(ids)s)"),
    ("conviction_history", "security_id = ANY(%(ids)s)"),
    ("earnings_data", "security_id = ANY(%(ids)s)"),
    ("nuwama_legacy", "security_id = ANY(%(ids)s)"),
    ("ollama_conviction", "security_id = ANY(%(ids)s)"),
    ("quality_score_snapshots", "security_id = ANY(%(ids)s)"),
    ("workflow_health", "security_id = ANY(%(ids)s)"),
    ("raw_payloads", "security_id = ANY(%(ids)s)"),
]
OTHERS = ["manual_inputs", "strict_rule_all", "universe_members", "prices_daily", "price_quotes", "price_ranges_52w", "stock_analysis",
          "model_accuracy", "continuous_thinking", "feature_signals", "feature_importance_log",
          "data_quality_checks", "indicators_daily", "ownership_snapshots", "block_deals",
          "analyst_ratings", "stock_news", "agent_results", "agent_thoughts", "conviction_snapshots",
          "entry_targets", "surprise_candidates", "sector_valuations", "workflow_runs", "alerts",
          "data_quarantine", "synthetic_insider_signals", "stock_final", "fundamental_snapshots"]


def deactivate(symbols):
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("UPDATE securities SET is_active = false WHERE symbol = ANY(%s) RETURNING symbol", (symbols,))
        done = [r[0] for r in cur.fetchall()]
        missing = sorted(set(symbols) - set(done))
        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('securities_deactivated', 'securities', 'pass', %s)""",
                    (psycopg.types.json.Jsonb({"symbols": done}),))
        conn.commit()
    print(f"deactivated: {', '.join(done) or 'none'}")
    if missing:
        print(f"not found: {', '.join(missing)}")
    return 0


def main():
    args = sys.argv[1:]
    hard = "--hard" in args
    symbols = [s.upper() for s in args if s != "--hard"]
    if not symbols:
        raise SystemExit("give at least one symbol")
    if not hard:
        return deactivate(symbols)
    # Forward-test rules are frozen: a stock the forward test has called keeps its price history, so it is deactivated, never deleted.
    with psycopg.connect(TARGET) as guard_conn, guard_conn.cursor() as guard_cur:
        guard_cur.execute("SELECT DISTINCT symbol FROM signal_forward_log WHERE symbol = ANY(%s)", (symbols,))
        protected = sorted(r[0] for r in guard_cur.fetchall())
    if protected:
        sys.exit(f"refused: {protected} appear in the forward test. Deactivate them (securities.is_active = false) instead of deleting.")
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol FROM securities WHERE symbol = ANY(%s)", (symbols,))
        found = cur.fetchall()
        if not found:
            print("nothing to remove")
            return 0
        ids = [r[0] for r in found]
        print("removing:", ", ".join(f"{s} (id {i})" for i, s in found))
        total = 0
        for table, cond in FIRST:
            cur.execute(f"DELETE FROM {table} WHERE {cond}", {"ids": ids})
            total += cur.rowcount
            if cur.rowcount:
                print(f"  {table}: {cur.rowcount}")
        for table in OTHERS:
            cur.execute(f"DELETE FROM {table} WHERE security_id = ANY(%(ids)s)", {"ids": ids})
            total += cur.rowcount
            if cur.rowcount:
                print(f"  {table}: {cur.rowcount}")
        # Sweep every other table that references securities. Retry failures (children that
        # reference other children) until none are left; a leftover failure rolls back everything.
        cur.execute("""SELECT DISTINCT tc.table_name FROM information_schema.table_constraints tc
                       JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name = tc.constraint_name
                       WHERE tc.constraint_type = 'FOREIGN KEY' AND ccu.table_name = 'securities'""")
        done = {t for t, _ in FIRST} | set(OTHERS) | {"securities"}
        pending = [r[0] for r in cur.fetchall() if r[0] not in done]
        for _ in range(10):
            if not pending:
                break
            still = []
            for table in pending:
                cur.execute("SAVEPOINT sweep")
                try:
                    cur.execute(f"DELETE FROM {table} WHERE security_id = ANY(%(ids)s)", {"ids": ids})
                    n = cur.rowcount
                    cur.execute("RELEASE SAVEPOINT sweep")
                    total += n
                    if n:
                        print(f"  {table}: {n}")
                except psycopg.Error:
                    cur.execute("ROLLBACK TO SAVEPOINT sweep")
                    cur.execute("RELEASE SAVEPOINT sweep")
                    still.append(table)
            pending = still
        if pending:
            raise SystemExit(f"could not clear {pending}; nothing was removed")
        cur.execute("DELETE FROM securities WHERE id = ANY(%(ids)s)", {"ids": ids})
        total += cur.rowcount
        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('securities_removed', 'securities', 'pass', %s)""",
                    (__import__("psycopg").types.json.Jsonb({"symbols": [s for _, s in found], "rows_deleted": total}),))
        conn.commit()
        print(f"deleted {total} rows in total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
