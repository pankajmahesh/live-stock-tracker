"""Forward test of each candidate model's picks.

snapshot: store each model's top 15 (by its own conviction, from the latest comparison run) plus the
          live Top 15 as 'live'. Price = last close on or before the pick date.
score:    fill 3, 6 and 12 month returns for horizons that have passed. Benchmark = median return of
          the same comparison universe (the 50 stocks) over the same window.
report:   average excess return and hit rate by source and horizon.
Usage: ./venv/bin/python db/model_picks.py snapshot|score|report
"""
import datetime as dt
import statistics
import sys

import psycopg

from dbconfig import TARGET
HORIZONS = {"3m": 91, "6m": 182, "12m": 365}


def close_on_or_before(cur, sid, day):
    cur.execute("SELECT close_price FROM prices_daily WHERE security_id=%s AND trade_date<=%s "
                "ORDER BY trade_date DESC LIMIT 1", (sid, day))
    r = cur.fetchone()
    return float(r[0]) if r else None


def snapshot(conn, today):
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT model FROM ollama_model_compare WHERE status='success'")
    models = [r[0] for r in cur.fetchall()]
    # the pick date is the last trading day, so prices are real closes
    cur.execute("SELECT MAX(trade_date) FROM prices_daily")
    pick_date = cur.fetchone()[0]
    for m in models:
        cur.execute("""SELECT s.id, s.symbol, c.conviction FROM (
                         SELECT DISTINCT ON (symbol) symbol, conviction FROM ollama_model_compare
                         WHERE model=%s AND status='success' AND conviction IS NOT NULL
                         ORDER BY symbol, run_at DESC) c
                       JOIN securities s ON s.symbol=c.symbol
                       ORDER BY c.conviction DESC, s.symbol LIMIT 15""", (m,))
        rows = [(sid, sym, float(cv)) for sid, sym, cv in cur.fetchall()]
        write_picks(cur, m, pick_date, rows)
    cur.execute("""SELECT s.id, s.symbol, t.conviction_score FROM top15_daily t JOIN securities s ON s.symbol=t.symbol
                   WHERE t.snapshot_date=(SELECT MAX(snapshot_date) FROM top15_daily) ORDER BY t.rank""")
    write_picks(cur, "quality_rules_v3", pick_date, [(sid, sym, float(cv or 0)) for sid, sym, cv in cur.fetchall()])
    conn.commit()
    print(f"snapshot {pick_date}: sources {models + ['quality_rules_v3']}")


def write_picks(cur, source, pick_date, rows):
    for i, (sid, sym, conv) in enumerate(rows, 1):
        px = close_on_or_before(cur, sid, pick_date)
        cur.execute("""INSERT INTO model_picks (source, pick_date, rank, symbol, conviction, price_at_pick)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (source, pick_date, rank) DO NOTHING""",
                    (source, pick_date, i, sym, conv, px))


def universe_ids(cur, source, pick_date):
    """Benchmark universe: the stocks the model scored (or the live Top 15 for 'live')."""
    if source in ("live", "quality_rules_v3"):
        cur.execute("SELECT security_id FROM stock_final WHERE price IS NOT NULL")
    else:
        cur.execute("""SELECT DISTINCT s.id FROM ollama_model_compare c JOIN securities s ON s.symbol=c.symbol
                       WHERE c.model=%s AND c.status='success'""", (source,))
    return [r[0] for r in cur.fetchall()]


def score(conn, today):
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT source, pick_date FROM model_picks")
    for source, pick_date in cur.fetchall():
        for label, days in HORIZONS.items():
            due = pick_date + dt.timedelta(days=days)
            if due > today:
                continue
            cur.execute(f"""SELECT p.rank, s.id, p.price_at_pick FROM model_picks p JOIN securities s ON s.symbol=p.symbol
                            WHERE p.source=%s AND p.pick_date=%s AND p.ret_{label} IS NULL""", (source, pick_date))
            picks = cur.fetchall()
            if not picks:
                continue
            bench_rets = []
            for sid in universe_ids(cur, source, pick_date):
                p0 = close_on_or_before(cur, sid, pick_date)
                p1 = close_on_or_before(cur, sid, due)
                if p0 and p1:
                    bench_rets.append(p1 / p0 - 1)
            if not bench_rets:
                continue
            bench = statistics.median(bench_rets)
            for rank, sid, p0 in picks:
                p1 = close_on_or_before(cur, sid, due)
                if p1 and p0:
                    cur.execute(f"""UPDATE model_picks SET ret_{label}=%s, bench_{label}=%s
                                    WHERE source=%s AND pick_date=%s AND rank=%s""",
                                (round(p1 / float(p0) - 1, 4), round(bench, 4), source, pick_date, rank))
    conn.commit()
    print("scored due horizons")


def report(conn):
    cur = conn.cursor()
    cur.execute("""SELECT source, COUNT(*), ROUND(AVG(ret_3m-bench_3m)*100,2), ROUND(AVG(ret_6m-bench_6m)*100,2),
                   ROUND(AVG(ret_12m-bench_12m)*100,2) FROM model_picks GROUP BY source ORDER BY source""")
    print("source | picks | excess 3m % | excess 6m % | excess 12m %")
    for row in cur.fetchall():
        print(" | ".join(str(x) for x in row))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    today = dt.date.today()
    with psycopg.connect(TARGET) as conn:
        {"snapshot": lambda c: snapshot(c, today), "score": lambda c: score(c, today),
         "report": report}.get(cmd, report)(conn)
