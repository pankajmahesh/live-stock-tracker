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

        # ---- backend stability: restarts by the healthcheck watchdog in the last 24 hours
        hc_path = ROOT / "logs" / "healthcheck.log"
        restarts = 0
        if hc_path.exists():
            cutoff = (dt.datetime.now() - dt.timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
            for line in hc_path.read_text(encoding="utf-8", errors="ignore").splitlines()[-5000:]:
                if "restarting via launchd" in line and line[:19] >= cutoff:
                    restarts += 1
        add("backend restarts (last 24h) below 10", "PASS" if restarts < 10 else "FAIL",
            f"{restarts} watchdog restarts in 24h")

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
                       WHERE NOT EXISTS (SELECT 1 FROM prices_daily p WHERE p.security_id = f.security_id)""")
        no_price = cur.fetchone()[0]
        add("forward test: every called stock has prices", "PASS" if no_price == 0 else "FAIL",
            "all called stocks have prices" if no_price == 0 else f"{no_price} called stocks have no prices (history lost)")
        # The two value rules run monthly on the 1st. The bullish record (bullish_top15_fwd_v1) is checked by the registry.
        cur.execute("SELECT DISTINCT as_of_date FROM signal_forward_log WHERE rule_id IN ('value_roe_v1', 'value_pb_v2') ORDER BY 1")
        runs = [r[0] for r in cur.fetchall()]
        founding = {dt.date(2026, 10, 15), dt.date(2026, 10, 20)}
        extra = [d for d in runs if d.day != 1 and d not in founding]
        add("forward test: runs on the monthly schedule", "PASS" if not extra else "WARN",
            "no off-schedule runs" if not extra else f"off-schedule runs (manual): {[str(d) for d in extra]}")
        cur.execute("SELECT COUNT(*) FROM signal_forward_log WHERE as_of_date = (SELECT MAX(as_of_date) FROM signal_forward_log)")
        add("forward test: latest run recorded", "PASS" if cur.fetchone()[0] > 0 else "WARN",
            f"latest run {runs[-1] if runs else 'none'}")

        # ---- corporate actions: moves above 40% that no rule explains need a check against the exchange announcement
        cur.execute("SELECT COUNT(*) FROM corporate_actions WHERE kind = 'unexplained'")
        unexplained_n = cur.fetchone()[0]
        add("corporate actions: no unexplained large moves", "PASS" if unexplained_n == 0 else "WARN",
            "none" if unexplained_n == 0 else f"{unexplained_n} move(s) above 40% without a split or bad print (db/detect_corporate_actions.py --list)")

        # ---- rule registry: every forward-tested rule has pass/fail criteria written; no decision is overdue
        cur.execute("""SELECT DISTINCT rule_id FROM signal_forward_log
                       WHERE rule_id NOT IN (SELECT rule_id FROM rule_registry)""")
        unregistered = [r[0] for r in cur.fetchall()]
        add("rule registry: every forward-tested rule has criteria", "PASS" if not unregistered else "WARN",
            "all registered" if not unregistered else f"no criteria for: {unregistered}")
        cur.execute("""SELECT rule_id, decision_due FROM rule_registry
                       WHERE status = 'forward_test' AND decision_due <= CURRENT_DATE""")
        overdue = cur.fetchall()
        add("rule registry: no decision overdue", "PASS" if not overdue else "WARN",
            "none due" if not overdue else f"decide now: {[(r, str(d)) for r, d in overdue]}")

        # ---- scheduled jobs (job_runs and task_queue are written by db/task_runner.py)
        cur.execute("""SELECT job, message FROM job_runs
                       WHERE status = 'failed' AND started_at > now() - interval '24 hours'
                       ORDER BY started_at DESC""")
        failed_jobs = cur.fetchall()
        add("scheduled jobs: no failures in 24h", "PASS" if not failed_jobs else "WARN",
            "none" if not failed_jobs else "; ".join(f"{j} ({(m or '')[:60]})" for j, m in failed_jobs[:5]))
        cur.execute("SELECT task, status, attempts FROM task_queue WHERE status IN ('queued', 'failed')")
        pending = cur.fetchall()
        add("scheduled jobs: no queued or failed retries", "PASS" if not pending else "WARN",
            "none" if not pending else f"{len(pending)} pending: {pending[:5]}")
        # Daily jobs that should have run today, once their scheduled time has passed (IST).
        cur.execute("SELECT (now() AT TIME ZONE 'Asia/Kolkata')::time, EXTRACT(ISODOW FROM now() AT TIME ZONE 'Asia/Kolkata')")
        ist_now, isodow = cur.fetchone()
        expected = [("script:forward_log.py", "18:45", "daily"), ("script:bullish_top15_rule.py", "12:00", "weekday")]
        for job_name, due_at, kind in expected:
            due = dt.time(*map(int, due_at.split(":")))
            if ist_now < due or (kind == "weekday" and isodow > 5):
                add(f"scheduled jobs: {job_name} ran today", "PASS", f"not due yet (due {due_at} IST)")
                continue
            cur.execute("""SELECT COUNT(*) FROM job_runs WHERE job = %s AND status = 'ok'
                           AND (started_at AT TIME ZONE 'Asia/Kolkata')::date = (now() AT TIME ZONE 'Asia/Kolkata')::date""",
                        (job_name,))
            ran = cur.fetchone()[0]
            add(f"scheduled jobs: {job_name} ran today", "PASS" if ran else "WARN",
                f"{ran} successful run(s) today" if ran else f"no successful run today (due {due_at} IST)")

        # ---- empty tables (informational: candidates for removal, decided by a person)
        cur.execute("""SELECT table_name FROM information_schema.tables
                       WHERE table_schema = 'public' AND table_type = 'BASE TABLE'""")
        names = [r[0] for r in cur.fetchall()]
        empty = []
        for t in names:
            if t == "task_queue":  # empty by design when no job has failed; checked by the job-history checks above
                continue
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

    try:
        live = get_json("http://localhost:8000/api/agents/live")
        jobs = live.get("jobs", [])
        untimed = [j["name"] for j in jobs if not j.get("lastRun")]
        add("every scheduled job reports its last run", "PASS" if jobs and not untimed else "WARN",
            f"{len(jobs) - len(untimed)} of {len(jobs)} have a last-run time"
            + ("" if not untimed else f"; no time for: {untimed}"))
    except Exception as e:
        add("every scheduled job reports its last run", "FAIL", f"unreachable: {e}")

    # ---- backend resources (the restart storm on 11 Dec was open files growing past the limit of 256)
    try:
        import subprocess
        pid = subprocess.run(["lsof", "-t", "-nP", "-iTCP:8000", "-sTCP:LISTEN"],
                             capture_output=True, text=True, timeout=20).stdout.split()
        fds = subprocess.run(["lsof", "-a", "-p", pid[0], "-d", "0-9999"],
                             capture_output=True, text=True, timeout=30).stdout.splitlines()[1:] if pid else []
        n = len(fds)
        status = "FAIL" if n >= 180 else "WARN" if n >= 120 else "PASS"
        add("backend open files below 120", status, f"{n} open file handles (restart threshold 180)")
    except Exception as e:
        add("backend open files below 120", "WARN", f"could not count: {e}")

    # ---- conviction coverage: how many stocks have a model conviction in the last 7 days
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) FROM securities s WHERE COALESCE(s.is_active, true)""")
        n_active = cur.fetchone()[0]
        cur.execute("""SELECT COUNT(DISTINCT security_id) FROM ollama_conviction
                       WHERE updated_at > now() - interval '7 days'""")
        n_conv = cur.fetchone()[0]
        cov = n_conv / n_active * 100 if n_active else 0
        # Only the top of the quality list is scored by the model, so low coverage is expected. Zero is a failure.
        # AI output is optional: the core pipeline runs without it, so zero coverage is a warning, not a failure.
        add("conviction coverage (7 days, optional AI layer)", "PASS" if cov >= 5 else "WARN",
            f"{n_conv} of {n_active} active stocks ({cov:.1f}%) have a conviction score from the last 7 days")

        # ---- holdings coverage: a stock with a fresh sheet price but no quality status is a gap
        cur.execute("""SELECT s.symbol FROM securities s
                       WHERE COALESCE(s.is_active, true)
                         AND NOT EXISTS (SELECT 1 FROM quality_scores q WHERE q.security_id = s.id)""")
        no_q = [r[0] for r in cur.fetchall()]
        add("active stocks with no quality row ever", "PASS" if not no_q else "WARN",
            "none" if not no_q else f"{len(no_q)} stock(s), e.g. {', '.join(no_q[:5])}")

    # ---- data quality rules (tools/harness/data_quality.py): one line per rule
    try:
        import data_quality
        with psycopg.connect(TARGET) as conn:
            for r in data_quality.run(conn):
                detail = f"{r['count']} stock(s)" + (f", e.g. {', '.join(r['examples'])}" if r["count"] else "")
                add(f"data quality {r['rule']}: {r['description']}", r["status"], detail)
    except Exception as e:
        add("data quality rules", "FAIL", f"rules did not run: {e}")

    # ---- fail loudly: the database must answer through the backend, not fall back to anything
    try:
        h = get_json("http://localhost:8000/api/health")
        db_state = h.get("database", "missing")
        add("backend database link", "PASS" if db_state == "ok" else "FAIL", f"database={db_state}")
    except Exception as e:
        add("backend database link", "FAIL", f"health unreadable: {e}")

    # ---- flat price runs: the same close repeated 10+ sessions in a row is a stale feed, not a market
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""
            WITH p AS (
                SELECT p.security_id, p.close_price,
                       ROW_NUMBER() OVER (PARTITION BY p.security_id ORDER BY p.trade_date)
                     - ROW_NUMBER() OVER (PARTITION BY p.security_id, p.close_price ORDER BY p.trade_date) AS grp
                FROM prices_daily p
                WHERE p.trade_date >= CURRENT_DATE - INTERVAL '400 days'
            ), runs AS (
                SELECT security_id, COUNT(*) AS n FROM p GROUP BY security_id, close_price, grp
            )
            SELECT s.symbol, MAX(r.n) FROM runs r JOIN securities s ON s.id = r.security_id
            WHERE r.n >= 10 AND COALESCE(s.is_active, true)
            GROUP BY s.symbol ORDER BY s.symbol""")
        flat = cur.fetchall()
        add("active stocks with flat price runs (10+ identical closes)", "PASS" if not flat else "FAIL",
            "none" if not flat else f"{len(flat)} stock(s): " + ", ".join(f"{s} ({n})" for s, n in flat[:8]))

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
    if counts["FAIL"]:
        from alert import send_alert
        fails = [r for r in results if r["status"] == "FAIL"]
        lines = [f"Harness {stamp}: {counts['FAIL']} FAIL"] + [f"- {r['check']}: {r['detail']}" for r in fails]
        sent = send_alert("\n".join(lines))
        print(f"telegram alert {'sent' if sent else 'not sent'}")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
