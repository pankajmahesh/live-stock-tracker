from pathlib import Path
"""Forward log for frozen rules. Calls are written once; returns are filled in when each horizon has passed.

Rule value_roe_v1 (frozen 2026-10-15, do not edit; a new idea gets a new rule_id):
    universe    all securities except banks, NBFCs and insurers (segment bank_nbfc),
                with market cap >= 500 Cr, ROE and P/B available and P/B > 0
    rank        P/B ranked low = good; ROE ranked high = good; rank_score = rank_pb + rank_roe
    call        lowest 20% of rank_score -> BUY, highest 20% -> SELL, rest -> HOLD
    rebalance   monthly; each run is kept, never overwritten
    horizons    3, 6 and 12 months from the run date; benchmark = median return of the run's universe

Rule value_pb_v2 (frozen 2026-10-20): same universe and calls as v1, but ranked on P/B alone (low = good).
    Added because a 2016-2025 point-in-time test found cheap P/B the only steady factor while ROE worked against it.
    It runs next to v1 so the two can be compared on the same dates and universe.

Usage:
    python db/forward_log.py snapshot [rule_id]   write today's calls (no-op if that rule already has today's run)
    python db/forward_log.py score                fill returns for horizons that have passed (all rules)
    python db/forward_log.py report [rule_id]     hit rates and returns by horizon, per run (all rules by default)
"""
import datetime as dt
import statistics
import sys

import psycopg
from psycopg.types.json import Jsonb  # noqa: F401  (kept for future raw fields)

from dbconfig import TARGET

UNIVERSE_TEXT = ("Universe: all securities except segment bank_nbfc, market cap >= 500 Cr, ROE and P/B present, "
                 "P/B > 0. ")
CALL_TEXT = "Call: lowest 20% of rank_score BUY, highest 20% SELL, rest HOLD. Monthly. "
HORIZON_TEXT = "Horizons 3, 6, 12 months; benchmark = median return of the run's universe."

RULES = {
    "value_roe_v1": UNIVERSE_TEXT + "Rank: P/B ascending (low = good) + ROE descending (high = good), "
                    "rank_score = sum. " + CALL_TEXT + HORIZON_TEXT,
    "value_pb_v2": UNIVERSE_TEXT + "Rank: P/B ascending (low = good) only, rank_score = P/B rank. "
                   + CALL_TEXT + HORIZON_TEXT,
}
VALUE_RULES = ("value_roe_v1", "value_pb_v2")
BULLISH_RULE_ID = "bullish_top15_fwd_v1"   # written by db/bullish_forward.py, scored here
RULES["bullish_top15_fwd_v1"] = "Bullish Top 15 (db/bullish_forward.py). Frozen 2026-12-14."
HORIZONS = {"3m": 91, "6m": 182, "12m": 365}


def universe_rows(conn, as_of):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT s.id, s.symbol, f.roe, f.market_cap_cr, t.price_to_book, p.close_price
            FROM securities s
            JOIN stock_final f ON f.security_id = s.id
            JOIN LATERAL (SELECT price_to_book FROM screener_top_ratios r WHERE r.security_id = s.id
                          ORDER BY as_of_date DESC LIMIT 1) t ON true
            JOIN LATERAL (SELECT close_price FROM prices_daily d WHERE d.security_id = s.id
                          AND d.trade_date <= %s ORDER BY d.trade_date DESC LIMIT 1) p ON true
            WHERE COALESCE(s.segment, '') <> 'bank_nbfc'
              AND f.market_cap_cr >= 500 AND f.roe IS NOT NULL
              AND t.price_to_book IS NOT NULL AND t.price_to_book > 0
        """, (as_of,))
        return cur.fetchall()


def snapshot_rule(conn, as_of, rule_id, rows):
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM signal_forward_log WHERE rule_id = %s AND as_of_date = %s LIMIT 1",
                    (rule_id, as_of))
        if cur.fetchone():
            print(f"{rule_id}: run for {as_of} already exists; not overwritten")
            return

    by_pb = sorted(rows, key=lambda r: float(r[4]))            # low P/B first
    by_roe = sorted(rows, key=lambda r: -float(r[2]))          # high ROE first
    rank_pb = {r[0]: i + 1 for i, r in enumerate(by_pb)}
    rank_roe = {r[0]: i + 1 for i, r in enumerate(by_roe)}
    if rule_id == "value_roe_v1":
        score_of = lambda sid: rank_pb[sid] + rank_roe[sid]
    elif rule_id == "value_pb_v2":
        score_of = lambda sid: rank_pb[sid]
    else:
        raise SystemExit(f"unknown rule {rule_id}")
    scored = sorted(rows, key=lambda r: score_of(r[0]))
    n = len(scored)
    k = n // 5
    out = []
    for i, r in enumerate(scored):
        sid, sym, roe, mcap, pb, px = r
        call = "BUY" if i < k else "SELL" if i >= n - k else "HOLD"
        out.append((rule_id, RULES[rule_id], as_of, sid, sym, call, float(pb),
                    float(roe) * 100, score_of(sid), float(px)))
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO signal_forward_log (rule_id, rule_text, as_of_date, security_id, symbol, call,
                pb_ratio, roe_pct, rank_score, price_at_call)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (rule_id, as_of_date, security_id) DO NOTHING
        """, out)
    conn.commit()
    counts = {c: sum(1 for o in out if o[5] == c) for c in ("BUY", "HOLD", "SELL")}
    print(f"{rule_id} run {as_of}: universe {n}, calls {counts}")


def snapshot(conn, as_of, only=None):
    rows = universe_rows(conn, as_of)
    if len(rows) < 50:
        print(f"only {len(rows)} stocks pass the universe filter; not writing a run")
        return
    for rule_id in VALUE_RULES:
        if only and rule_id != only:
            continue
        snapshot_rule(conn, as_of, rule_id, rows)
    if not only or only == BULLISH_RULE_ID:
        import bullish_forward  # its own universe and picks; see db/bullish_forward.py
        bullish_forward.snapshot(conn, as_of)


def price_on_or_before(cur, sid, day):
    cur.execute("SELECT close_price FROM prices_daily WHERE security_id = %s AND trade_date <= %s "
                "ORDER BY trade_date DESC LIMIT 1", (sid, day))
    row = cur.fetchone()
    return float(row[0]) if row else None


def score(conn, today):
    for rule_id in RULES:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT as_of_date FROM signal_forward_log WHERE rule_id = %s ORDER BY 1",
                        (rule_id,))
            runs = [r[0] for r in cur.fetchall()]
        for run in runs:
            with conn.cursor() as cur:
                cur.execute("SELECT id, security_id, price_at_call FROM signal_forward_log "
                            "WHERE rule_id = %s AND as_of_date = %s", (rule_id, run))
                rows = cur.fetchall()
                for label, days in HORIZONS.items():
                    due = run + dt.timedelta(days=days)
                    if due > today:
                        continue
                    rets = {}
                    for rid, sid, p0 in rows:
                        p1 = price_on_or_before(cur, sid, due)
                        if p1 is not None:
                            rets[rid] = p1 / float(p0) - 1
                    if not rets:
                        continue
                    bench = statistics.median(rets.values())
                    cur.executemany(f"UPDATE signal_forward_log SET ret_{label} = %s, bench_{label} = %s "
                                    "WHERE id = %s",
                                    [(round(v, 4), round(bench, 4), rid) for rid, v in rets.items()])
                cur.execute("UPDATE signal_forward_log SET scored_at = now() WHERE rule_id = %s AND as_of_date = %s "
                            "AND ret_12m IS NOT NULL", (rule_id, run))
            conn.commit()
            print(f"scored {rule_id} run {run}")


def report(conn, only=None):
    """Forward-test report. Runs off the monthly schedule (not on the 1st) are flagged, and price sources are shown."""
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT as_of_date FROM signal_forward_log ORDER BY 1")
        dates = [r[0] for r in cur.fetchall()]
        founding = {dt.date(2026, 10, 15), dt.date(2026, 10, 20)}  # first run of each rule, not subject to the 1st-of-month rule
        off = [d for d in dates if d.day != 1 and d not in founding]
        print("runs:", ", ".join(str(d) for d in dates))
        if off:
            print("off-schedule runs (not on the 1st; kept, but outside the monthly rule):", ", ".join(str(d) for d in off))
        cur.execute("""SELECT p.source, COUNT(*) FROM prices_daily p JOIN securities s ON s.id = p.security_id
                       WHERE p.trade_date >= '2026-10-14' AND s.symbol IN (SELECT DISTINCT symbol FROM signal_forward_log)
                       GROUP BY 1 ORDER BY 2 DESC""")
        print("price sources for forward-test prices since 14 Oct:", cur.fetchall())
    fmt = lambda v: "   -   " if v is None else f"{float(v) * 100:+7.2f}%"
    for rule_id in RULES:
        if only and rule_id != only:
            continue
        with conn.cursor() as cur:
            cur.execute("""
                SELECT as_of_date, call, COUNT(*), AVG(ret_3m - bench_3m), AVG(ret_6m - bench_6m),
                       AVG(ret_12m - bench_12m)
                FROM signal_forward_log WHERE rule_id = %s GROUP BY 1, 2 ORDER BY 1, 2
            """, (rule_id,))
            rows = cur.fetchall()
        print(f"== {rule_id}")
        if not rows:
            print("no runs yet")
            continue
        print("run        call  n     excess 3m   excess 6m   excess 12m  (excess = call return minus median)")
        for d, c, n, e3, e6, e12 in rows:
            print(f"{d}  {c:4s}  {n:5d}  {fmt(e3)}  {fmt(e6)}  {fmt(e12)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    today = dt.date.today()
    with psycopg.connect(TARGET) as conn:
        if cmd == "snapshot":
            snapshot(conn, today, arg)
        elif cmd == "score":
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "harness"))
            from gate import rule_close_complete, last_trading_day
            session = last_trading_day(today)  # weekends score Friday's close
            with conn.cursor() as gcur:
                ok, msg = rule_close_complete(gcur, session)
            if not ok:
                print(f"BLOCK forward log score: {msg}", flush=True)
                sys.exit(1)
            score(conn, today)
        elif cmd == "report":
            report(conn, arg)
        else:
            sys.exit(__doc__)
