"""Gated daily refresh: context check, policy gate, then the daily close, then a post-check. Logs every decision.

Usage:
    ./venv/bin/python tools/harness/run_daily.py 2026-11-11          # run for a session date
    ./venv/bin/python tools/harness/run_daily.py 2026-11-11 --check  # gate only, changes nothing

Steps (each one is a single job; the gate decides whether it runs):
  1. Gate: quotes exist for the session (blocks the close if not).
  2. Close: db/append_daily_close.py for the date (inserts only missing rows).
  3. Post-check: most active stocks have a close for the date (reported, not reverted).
The run writes a JSON log to logs/harness/ and prints a summary.
"""
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "db"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg  # noqa: E402

from dbconfig import TARGET  # noqa: E402
from gate import check_before_close, rule_close_complete  # noqa: E402
import data_quality  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
LOG_DIR = ROOT / "logs" / "harness"


def run_close(day: dt.date) -> int:
    proc = subprocess.run([str(ROOT / "venv" / "bin" / "python"), "db/append_daily_close.py", day.isoformat()],
                          cwd=ROOT, capture_output=True, text=True)
    return proc.returncode


def quarantine_outliers(day: dt.date) -> int:
    """Flag closes that moved more than 50% from the previous close. The price is kept; the row goes to quarantine for review."""
    from gate import quarantine
    n = 0
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.symbol, s.id, p.close_price, prev.close_price, prev.trade_date
                       FROM prices_daily p JOIN securities s ON s.id = p.security_id
                       JOIN LATERAL (SELECT close_price, trade_date FROM prices_daily x
                                     WHERE x.security_id = p.security_id AND x.trade_date < p.trade_date
                                     ORDER BY x.trade_date DESC LIMIT 1) prev ON true
                       WHERE p.trade_date = %s AND COALESCE(s.is_active, true)
                         AND ABS(p.close_price / prev.close_price - 1) > 0.5""", (day,))
        for symbol, sid, close, prev_close, prev_day in cur.fetchall():
            quarantine(cur, symbol, "close_check",
                       f"close {close} moved more than 50% from {prev_close} on {prev_day}",
                       {"session": day.isoformat(), "close": float(close), "prev_close": float(prev_close)})
            n += 1
        conn.commit()
    return n


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    day = dt.date.fromisoformat(argv[0])
    check_only = "--check" in argv
    started = dt.datetime.now(IST)
    record = {"session": day.isoformat(), "started": started.isoformat(timespec="seconds"), "steps": []}

    allowed, msgs = check_before_close(day)
    record["steps"].append({"step": "gate: quotes for session", "allowed": allowed, "messages": msgs})
    print("\n".join(msgs))

    if check_only:
        record["outcome"] = "check only, nothing changed"
    elif not allowed:
        record["outcome"] = "blocked: close not built"
    else:
        rc = run_close(day)
        record["steps"].append({"step": "close", "exit_code": rc})
        with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
            ok, msg = rule_close_complete(cur, day)
        record["steps"].append({"step": "post-check: close complete", "allowed": ok, "messages": [msg]})
        flagged = quarantine_outliers(day)
        record["steps"].append({"step": "quarantine: large moves", "flagged": flagged})
        print(f"quarantined {flagged} close(s) with moves over 50%")
        with psycopg.connect(TARGET) as conn:
            dq = data_quality.run(conn)
        dq_counts = data_quality.summarize(dq)
        dq_flagged = [f"{r['rule']}: {r['count']}" for r in dq if r["status"] != "PASS"]
        record["steps"].append({"step": "data quality rules", "counts": dq_counts, "messages": dq_flagged})
        # Historical P/E screen (rule hpe_v1): rebuilt after each close, read by the Top 15 tab
        import hpe_screen
        with psycopg.connect(TARGET) as conn:
            hpe = hpe_screen.run(conn, today=day)
        record["steps"].append({"step": "historical P/E screen (hpe_v1)", "qualifying": hpe["qualifying"],
                                "messages": [f"top 15: {', '.join(hpe['top15'])}"]})
        print(f"historical P/E screen: {hpe['qualifying']} qualifying")
        print(f"data quality: {dq_counts['PASS']} pass, {dq_counts['WARN']} warn, {dq_counts['FAIL']} fail"
              + (f" ({'; '.join(dq_flagged)})" if dq_flagged else ""))
        print(("PASS " if ok else "WARN ") + msg)
        record["outcome"] = "close built" if rc == 0 and ok else "close built with warnings"

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out = LOG_DIR / f"run_daily_{day.isoformat()}_{started.strftime('%H%M%S')}.json"
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(f"outcome: {record['outcome']}. Log: {out}")
    return 0 if record["outcome"] in ("check only, nothing changed", "close built") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
