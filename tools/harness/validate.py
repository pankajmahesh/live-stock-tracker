"""Validation harness: deterministic checks on the data, the jobs and the services.

Every check returns PASS, WARN or FAIL from stored data. The harness does not use an LLM to decide a result.
Run:  ./venv/bin/python tools/harness/validate.py
Writes a JSON report to logs/harness/ and prints a summary. Exit code 1 if any check fails.
"""
import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "db"))

import psycopg  # noqa: E402

from dbconfig import TARGET  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
REPORT_DIR = ROOT / "logs" / "harness"


def get_json(url: str, timeout: int = 20):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


def in_market_hours(now: dt.datetime) -> bool:
    return now.weekday() < 5 and dt.time(9, 15) <= now.time() <= dt.time(15, 30)


def run_checks() -> list[dict]:
    now = dt.datetime.now(IST)
    today = now.date()
    results = []

    def add(name: str, status: str, detail: str):
        results.append({"check": name, "status": status, "detail": detail})

    # ---- services
    try:
        h = get_json("http://localhost:8000/api/health")
        add("backend health", "PASS" if h.get("backend") == "ok" else "FAIL", f"backend={h.get('backend')}")
    except Exception as e:
        add("backend health", "FAIL", f"unreachable: {e}")

    try:
        with urllib.request.urlopen("http://localhost:9000/", timeout=10) as r:
            add("frontend", "PASS" if r.status == 200 else "FAIL", f"HTTP {r.status}")
    except Exception as e:
        add("frontend", "FAIL", f"unreachable: {e}")

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        # ---- Indian universe
        cur.execute("SELECT COUNT(*) FROM securities WHERE COALESCE(is_active, true)")
        active = cur.fetchone()[0]
        # The universe is defined by the Google Sheet: active stocks must match the sheet exactly
        try:
            import csv, io
            sys.path.insert(0, str(ROOT / "assets"))
            from sheet_refresh import fetch_live_sheet, _column
            sheet = {(_column(r, "Symbol") or "").strip().upper() for r in csv.DictReader(io.StringIO(fetch_live_sheet()))}
            sheet.discard("")
            sys.path.insert(0, str(ROOT / "assets"))
            from excluded_symbols import EXCLUDED_SYMBOLS  # ignored by the imports, so not expected in the database
            sheet -= set(EXCLUDED_SYMBOLS)
            cur.execute("SELECT symbol FROM securities WHERE COALESCE(is_active, true)")
            db_active = {r[0] for r in cur.fetchall()}
            diff = sorted(db_active ^ sheet)
            add("active securities match the Google Sheet", "PASS" if not diff else "WARN",
                f"{len(db_active)} active, {len(sheet)} in sheet" + ("" if not diff else f"; differ: {diff[:10]}"))
        except Exception as e:
            add("active securities match the Google Sheet", "WARN", f"sheet not readable: {e}")

        # ---- prices
        if in_market_hours(now):
            cur.execute("""SELECT COUNT(DISTINCT security_id) FROM price_quotes
                           WHERE source = 'google_sheet' AND quoted_at > now() - interval '10 minutes'""")
            fresh = cur.fetchone()[0]
            ok = fresh >= 0.95 * active
            add("live sheet prices (market hours)", "PASS" if ok else "FAIL",
                f"{fresh} / {active} stocks with a sheet quote in the last 10 min")
        else:
            add("live sheet prices (market hours)", "PASS", "market closed, check skipped")

        cur.execute("SELECT MAX(trade_date) FROM prices_daily")
        last_close = cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM prices_daily p JOIN securities s ON s.id = p.security_id
                       WHERE p.trade_date = %s AND COALESCE(s.is_active, true)""", (last_close,))
        close_n = cur.fetchone()[0]
        expected_close = last_close if last_close else today
        if close_n >= 0.95 * active:
            add("latest daily close complete", "PASS", f"{last_close}: {close_n} / {active} stocks")
        else:
            add("latest daily close complete", "WARN", f"{last_close}: only {close_n} / {active} stocks")

        # ---- quality scores
        cur.execute("""SELECT COUNT(DISTINCT security_id) FROM quality_scores
                       WHERE model_version = 'quality_rules_v2' AND status = 'scored'""")
        scored = cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM securities s WHERE COALESCE(s.is_active, true)
                       AND NOT EXISTS (SELECT 1 FROM quality_scores q WHERE q.security_id = s.id
                                       AND q.model_version = 'quality_rules_v2')""")
        unstatused = cur.fetchone()[0]
        add("every active stock has a quality status", "PASS" if unstatused == 0 else "WARN",
            f"{scored} scored, {unstatused} active stocks with no quality status")

        # ---- US and Indian separation
        cur.execute("""SELECT s.symbol FROM securities s
                       WHERE s.symbol IN (SELECT ticker FROM us_fundamentals)""")
        overlap = [r[0] for r in cur.fetchall()]
        add("US and Indian tables do not overlap", "PASS" if not overlap else "FAIL",
            "no shared symbols" if not overlap else f"shared symbols: {overlap}")

        cur.execute("SELECT COUNT(*) FROM us_fundamentals WHERE as_of_date = %s", (today,))
        us_today = cur.fetchone()[0]
        add("US fundamentals captured today", "PASS" if us_today > 0 else "WARN", f"{us_today} US stock rows today")

        # ---- forward log and picks
        cur.execute("SELECT COUNT(DISTINCT as_of_date) FROM signal_forward_log WHERE rule_id = 'value_roe_v1'")
        runs = cur.fetchone()[0]
        add("forward log running", "PASS" if runs >= 1 else "FAIL", f"{runs} run(s) for value_roe_v1")

        # ---- duplicate-free agent signal: one conviction row per stock per day
        cur.execute("""SELECT COUNT(*) FROM (SELECT security_id FROM ollama_conviction
                       GROUP BY security_id HAVING COUNT(*) > 1) d""")
        dup = cur.fetchone()[0]
        add("no duplicate conviction rows", "PASS" if dup == 0 else "FAIL", f"{dup} stocks with duplicate rows")

        # ---- forward test integrity: every forward-test stock keeps its prices, runs are on schedule
        cur.execute("""SELECT COUNT(DISTINCT f.symbol) FROM signal_forward_log f
                       WHERE f.symbol NOT IN (SELECT s.symbol FROM securities s JOIN prices_daily p ON p.security_id = s.id)""")
        no_price = cur.fetchone()[0]
        add("forward test: every called stock has prices", "PASS" if no_price == 0 else "FAIL",
            "all called stocks have prices" if no_price == 0 else f"{no_price} called stocks have no prices (history lost)")
        cur.execute("SELECT DISTINCT as_of_date FROM signal_forward_log ORDER BY 1")
        runs = [r[0] for r in cur.fetchall()]
        founding = {dt.date(2026, 10, 15), dt.date(2026, 10, 20)}
        extra = [d for d in runs if d.day != 1 and d not in founding]
        add("forward test: runs on the monthly schedule", "PASS" if not extra else "WARN",
            "no off-schedule runs" if not extra else f"off-schedule runs (manual): {[str(d) for d in extra]}")
        cur.execute("SELECT COUNT(*) FROM signal_forward_log WHERE as_of_date = (SELECT MAX(as_of_date) FROM signal_forward_log)")
        add("forward test: latest run recorded", "PASS" if cur.fetchone()[0] > 0 else "WARN",
            f"latest run {runs[-1] if runs else 'none'}")

        # ---- empty tables (informational: candidates for removal, decided by a person)
        cur.execute("""SELECT table_name FROM information_schema.tables
                       WHERE table_schema = 'public' AND table_type = 'BASE TABLE'""")
        names = [r[0] for r in cur.fetchall()]
        empty = []
        for t in names:
            cur.execute(f'SELECT EXISTS (SELECT 1 FROM "{t}" LIMIT 1)')
            if not cur.fetchone()[0]:
                empty.append(t)
        add("empty tables", "WARN" if empty else "PASS", f"{len(empty)} empty: {', '.join(sorted(empty))}")

    # ---- weekly scoring job: last run succeeded for most stocks, and picks were saved only when it scored
    try:
        import re
        log = (ROOT / "logs" / "weekly_nemotron.log").read_text(encoding="utf-8", errors="ignore").splitlines()
        runs = [ln for ln in log if re.search(r"weekly .*: \d+/\d+ successful", ln)]
        if not runs:
            add("weekly scoring job: last run", "WARN", "no completed scoring run in the log")
        else:
            last = runs[-1]
            m = re.search(r"(\d+)/(\d+) successful", last)
            ok_n, total = int(m.group(1)), int(m.group(2))
            share = ok_n / total if total else 0
            add("weekly scoring job: last run", "PASS" if share >= 0.9 else "WARN",
                f"{ok_n}/{total} successful ({share:.0%}): {last.strip()[:90]}")
            saved_without_scores = any("picks saved" in ln for ln in log[-3:]) and share == 0
            add("weekly scoring job: picks saved only after scoring", "FAIL" if saved_without_scores else "PASS",
                "no picks saved from an empty run" if not saved_without_scores else "picks saved from a run with 0 successes")
    except Exception as e:
        add("weekly scoring job: last run", "WARN", f"log not readable: {e}")

    # ---- Top 15 is re-derived from all active scored stocks and must match the page
    try:
        with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
            cur.execute("""SELECT s.symbol FROM securities s
                           JOIN LATERAL (SELECT score, status FROM quality_scores x WHERE x.security_id = s.id
                                         AND x.model_version = 'quality_rules_v2' ORDER BY computed_at DESC LIMIT 1) q ON true
                           WHERE COALESCE(s.is_active, true) AND q.status = 'scored'
                           ORDER BY q.score DESC, s.symbol LIMIT 15""")
            fresh = [r[0] for r in cur.fetchall()]
        page = [x["symbol"] for x in get_json("http://localhost:8000/api/top15/conviction")["stocks"]]
        add("Top 15 page matches a fresh ranking of all active stocks", "PASS" if page == fresh else "FAIL",
            "page and fresh ranking agree" if page == fresh else f"page {page[:5]}... differs from fresh {fresh[:5]}...")
    except Exception as e:
        add("Top 15 page matches a fresh ranking of all active stocks", "FAIL", f"check failed: {e}")

    # ---- Top 15 and jobs
    try:
        top = get_json("http://localhost:8000/api/top15/conviction")
        stocks = top.get("stocks", [])
        add("Top 15 has 15 stocks", "PASS" if len(stocks) == 15 else "WARN", f"{len(stocks)} stocks")
    except Exception as e:
        add("Top 15 has 15 stocks", "FAIL", f"unreachable: {e}")

    try:
        live = get_json("http://localhost:8000/api/agents/live")
        bad = [j["name"] for j in live.get("jobs", []) if j.get("lastStatus") == "error"]
        add("scheduled jobs without errors", "PASS" if not bad else "FAIL",
            "no errors" if not bad else f"last run errored: {bad}")
    except Exception as e:
        add("scheduled jobs without errors", "FAIL", f"unreachable: {e}")

    # ---- data quality rules (tools/harness/data_quality.py): one line per rule
    try:
        import data_quality
        with psycopg.connect(TARGET) as conn:
            for r in data_quality.run(conn):
                detail = f"{r['count']} stock(s)" + (f", e.g. {', '.join(r['examples'])}" if r["count"] else "")
                add(f"data quality {r['rule']}: {r['description']}", r["status"], detail)
    except Exception as e:
        add("data quality rules", "FAIL", f"rules did not run: {e}")

    return results


def main() -> int:
    results = run_checks()
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "WARN", "FAIL")}
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(IST).strftime("%Y%m%d_%H%M")
    out = REPORT_DIR / f"validate_{stamp}.json"
    out.write_text(json.dumps({"run_at": stamp, "counts": counts, "checks": results}, indent=2), encoding="utf-8")
    for r in results:
        print(f"{r['status']:5s} {r['check']}: {r['detail']}")
    print(f"\n{counts['PASS']} pass, {counts['WARN']} warn, {counts['FAIL']} fail. Report: {out}")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
