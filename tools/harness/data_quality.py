"""Data quality rules: deterministic checks on stored prices and fundamentals.

Each rule has a fixed threshold (below) and returns PASS, WARN or FAIL with the stocks it found.
Rules never change a value. Failing values are:
  - written to data_quality_checks (log of every finding, one row per stock per rule), and
  - for hard failures and large price moves, written to data_quarantine for review (once per stock per day).

Run:  ./venv/bin/python tools/harness/data_quality.py
Also called by tools/harness/validate.py, so results show in the Operations > Harness tab.
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "db"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg  # noqa: E402

from dbconfig import TARGET  # noqa: E402
from gate import quarantine  # noqa: E402

# ---- fixed thresholds (review here)
MOVE_LIMIT = 0.50          # a close more than 50% away from the previous close is flagged
STALE_CLOSE_DAYS = 5       # an active stock with no close in this many sessions is flagged
SNAPSHOT_MAX_AGE_DAYS = 45 # Screener snapshot older than this is flagged
PE_MAX = 1000              # stock P/E above this is flagged (usually a data error)
ROE_RANGE = (-100, 200)    # ROE outside this range (percent) is flagged
MAX_EXAMPLES = 5


def _rule_result(code: str, desc: str, status: str, hits: list[dict]) -> dict:
    return {"rule": code, "description": desc, "status": status, "count": len(hits),
            "examples": [h["symbol"] for h in hits[:MAX_EXAMPLES]], "hits": hits}


def _already_quarantined(cur, symbol: str, source: str, today: dt.date) -> bool:
    cur.execute("""SELECT 1 FROM data_quarantine WHERE symbol = %s AND source = %s
                   AND quarantined_at::date = %s LIMIT 1""", (symbol, source, today))
    return cur.fetchone() is not None


def _log(cur, code: str, entity: str, hits: list[dict], status: str, now: dt.datetime) -> None:
    for h in hits:
        cur.execute("""INSERT INTO data_quality_checks (checked_at, check_name, entity_type, security_id, status, detail)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (now, code, entity, h.get("security_id"), status.lower(), json.dumps(h, default=str)))


def run(conn, write: bool = True) -> list[dict]:
    now = dt.datetime.now().astimezone()
    today = now.date()
    results = []
    with conn.cursor() as cur:
        cur.execute("SELECT MAX(trade_date) FROM prices_daily")
        session = cur.fetchone()[0]

        # ---- prices
        cur.execute("""SELECT s.id, s.symbol, p.close_price, p.trade_date FROM prices_daily p
                       JOIN securities s ON s.id = p.security_id
                       WHERE COALESCE(s.is_active, true) AND p.trade_date > %s - (%s * INTERVAL '1 day')
                         AND (p.close_price IS NULL OR p.close_price <= 0)""",
                    (session, STALE_CLOSE_DAYS + 5))
        hits = [{"security_id": r[0], "symbol": r[1], "close": None if r[2] is None else float(r[2]),
                 "trade_date": str(r[3])} for r in cur.fetchall()]
        results.append(_rule_result("PX1", "close missing or not positive (last 2 weeks)",
                                    "FAIL" if hits else "PASS", hits))
        if write and hits:
            for h in hits:
                if not _already_quarantined(cur, h["symbol"], "data_quality", today):
                    quarantine(cur, h["symbol"], "data_quality", "close missing or not positive", h)

        cur.execute("""WITH l AS (SELECT p.security_id, p.close_price, p.trade_date,
                              LAG(p.close_price) OVER (PARTITION BY p.security_id ORDER BY p.trade_date) AS prev
                              FROM prices_daily p)
                       SELECT s.id, s.symbol, l.close_price, l.prev, l.trade_date FROM l
                       JOIN securities s ON s.id = l.security_id
                       WHERE COALESCE(s.is_active, true) AND l.trade_date = %s AND l.prev > 0 AND l.close_price > 0
                         AND ABS(l.close_price / l.prev - 1) > %s""", (session, MOVE_LIMIT))
        hits = [{"security_id": r[0], "symbol": r[1], "close": float(r[2]), "prev_close": float(r[3]),
                 "trade_date": str(r[4])} for r in cur.fetchall()]
        results.append(_rule_result("PX2", f"close moved more than {MOVE_LIMIT:.0%} on the latest session",
                                    "WARN" if hits else "PASS", hits))
        if write and hits:
            for h in hits:
                if not _already_quarantined(cur, h["symbol"], "data_quality", today):
                    quarantine(cur, h["symbol"], "data_quality",
                               f"close {h['close']} moved more than {MOVE_LIMIT:.0%} from {h['prev_close']}", h)

        cur.execute("""SELECT s.id, s.symbol, MAX(p.trade_date) FROM securities s
                       LEFT JOIN prices_daily p ON p.security_id = s.id
                       WHERE COALESCE(s.is_active, true) GROUP BY s.id, s.symbol
                       HAVING MAX(p.trade_date) IS NULL OR MAX(p.trade_date) < %s - (%s * INTERVAL '1 day')""",
                    (session, STALE_CLOSE_DAYS))
        hits = [{"security_id": r[0], "symbol": r[1], "last_close_date": str(r[2]) if r[2] else None}
                for r in cur.fetchall()]
        results.append(_rule_result("PX3", f"active stock with no close in the last {STALE_CLOSE_DAYS} sessions",
                                    "WARN" if hits else "PASS", hits))

        # ---- fundamentals (latest Screener snapshot per stock)
        latest = """SELECT DISTINCT ON (r.security_id) r.security_id, s.symbol, r.as_of_date, r.current_price,
                            r.market_cap_cr, r.price_to_book, r.stock_pe, r.roe_pct, r.debt_to_equity
                     FROM screener_top_ratios r JOIN securities s ON s.id = r.security_id
                     WHERE COALESCE(s.is_active, true)
                     ORDER BY r.security_id, r.as_of_date DESC"""

        cur.execute(f"SELECT * FROM ({latest}) x WHERE x.current_price IS NULL OR x.current_price <= 0")
        hits = [{"security_id": r[0], "symbol": r[1], "current_price": None if r[3] is None else float(r[3])}
                for r in cur.fetchall()]
        results.append(_rule_result("FU1", "current price missing or not positive in the latest snapshot",
                                    "FAIL" if hits else "PASS", hits))
        if write and hits:
            for h in hits:
                if not _already_quarantined(cur, h["symbol"], "data_quality", today):
                    quarantine(cur, h["symbol"], "data_quality", "current price missing or not positive", h)

        checks = [
            ("FU2", "market cap missing or not positive", "WARN",
             "market_cap_cr IS NULL OR market_cap_cr <= 0", ["market_cap_cr"]),
            ("FU3", "price to book is negative", "WARN",
             "price_to_book < 0", ["price_to_book"]),
            ("FU4", f"stock P/E above {PE_MAX}", "WARN",
             f"stock_pe > {PE_MAX}", ["stock_pe"]),
            ("FU5", f"ROE outside {ROE_RANGE[0]} to {ROE_RANGE[1]} percent", "WARN",
             f"roe_pct < {ROE_RANGE[0]} OR roe_pct > {ROE_RANGE[1]}", ["roe_pct"]),
            ("FU6", "debt to equity is negative", "WARN",
             "debt_to_equity < 0", ["debt_to_equity"]),
        ]
        for code, desc, level, cond, fields in checks:
            cur.execute(f"SELECT * FROM ({latest}) x WHERE {cond}")
            cols = [d.name for d in cur.description]
            hits = []
            for row in cur.fetchall():
                rec = dict(zip(cols, row))
                hits.append({"security_id": rec["security_id"], "symbol": rec["symbol"],
                             **{f: (None if rec[f] is None else float(rec[f])) for f in fields}})
            results.append(_rule_result(code, desc, level if hits else "PASS", hits))

        cur.execute(f"SELECT * FROM ({latest}) x WHERE x.as_of_date < %s - (%s * INTERVAL '1 day')",
                    (today, SNAPSHOT_MAX_AGE_DAYS))
        hits = [{"security_id": r[0], "symbol": r[1], "as_of_date": str(r[2])} for r in cur.fetchall()]
        results.append(_rule_result("FU7", f"latest Screener snapshot older than {SNAPSHOT_MAX_AGE_DAYS} days",
                                    "WARN" if hits else "PASS", hits))

        if write:
            for r in results:
                if r["status"] != "PASS":
                    _log(cur, r["rule"], "securities", r["hits"], r["status"], now)
        conn.commit()
    return results


def summarize(results: list[dict]) -> dict:
    return {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "WARN", "FAIL")}


def main() -> int:
    with psycopg.connect(TARGET) as conn:
        results = run(conn)
    for r in results:
        ex = f" e.g. {', '.join(r['examples'])}" if r["count"] else ""
        print(f"{r['status']:5s} {r['rule']} {r['description']}: {r['count']}{ex}")
    counts = summarize(results)
    print(f"\n{counts['PASS']} pass, {counts['WARN']} warn, {counts['FAIL']} fail")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
