"""Live agent status for the dashboard, built from real signals (not simulated).

An agent is 'active' when its latest real event is recent, otherwise 'idle'.
  Price Fetcher         latest live quote in price_quotes
  Analysis Engine       latest conviction write in ollama_conviction (Ollama job), with rows saved in the last 10 min
  Screener Capture      capture_screener_pages processes running now
  Top 15 Ranker        logs/harness/top15_latest.json written by db/top15_rule.py (active while it runs)
  Backtest Runner      backtest processes running; latest result file in logs/harness
  Data Validation      latest validate_*.json report in logs/harness
  Healthcheck Watchdog logs/healthcheck.log written every 5 min (active if written in the last 10 min)
  News and Filings     latest announcement in company_events
Scheduled jobs (reported under 'jobs', not agents): every com.portfolio.* launchd entry, with its schedule,
  last run time (log file) and whether that run finished cleanly.
"""
import datetime as dt
import glob
import os
import re
import subprocess
from pathlib import Path

from fastapi import APIRouter

agents_live_bp = APIRouter(prefix="/api", tags=["agents"])

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs" / "harness"
ACTIVE_WINDOW = dt.timedelta(minutes=3)


def _log_time(name: str):
    p = ROOT / "logs" / name
    if not p.exists():
        return None
    return dt.datetime.fromtimestamp(os.path.getmtime(p))


def _file_time(p: Path):
    return dt.datetime.fromtimestamp(os.path.getmtime(p)) if p.exists() else None


def _latest_file_time(folder: Path, patterns: tuple):
    files = [f for pat in patterns for f in glob.glob(str(folder / pat))]
    return _file_time(Path(max(files, key=os.path.getmtime))) if files else None


def _proc_running(pattern: str) -> int:
    try:
        out = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True)
        return len([x for x in out.stdout.split() if x.strip()])
    except Exception:
        return 0


def _screener_running() -> int:
    return _proc_running("capture_screener_pages")


def _job_status(log_name: str) -> str:
    """Status of a job's most recent run, read from the last few lines of its log.

    'blocked' when the policy gate refused to run, 'error' for a real failure, 'ok' when the run finished,
    otherwise 'unknown'. Only the last lines count, so an old failure does not stick after a clean run.
    """
    p = ROOT / "logs" / log_name if not Path(log_name).is_absolute() else Path(log_name)
    if not p.exists():
        return "unknown"
    lines = [ln for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()][-60:]
    if not lines:
        return "unknown"
    tail = lines[-6:]
    last = tail[-1].lower()
    if last.startswith("block") or "block forward log" in last or "outcome: blocked" in last:
        return "blocked"
    # A failure counts unless a success line comes after it. Errors can sit above the last few lines
    # (a traceback is often 20+ lines long), so the whole recent window is checked.
    lowered = [ln.lower() for ln in lines]
    fail_idx = max((i for i, ln in enumerate(lowered)
                    if "traceback" in ln or re.search(r"\w+error\b", ln) or re.search(r"failed [1-9]", ln) or re.search(r"=(down|fail)", ln)),
                   default=-1)
    ok_words = ("finished", "inserted", "saved", "outcome:", "done", "scored ", "=ok")
    ok_idx = max((i for i, ln in enumerate(lowered) if any(w in ln for w in ok_words)), default=-1)
    if fail_idx >= 0 and fail_idx > ok_idx:
        return "error"
    if ok_idx >= 0:
        return "ok"
    return "unknown"


def job(name: str, script: str, log_name: str, schedule: str):
    last = _log_time(log_name)
    return {
        "name": name,
        "script": script,
        "schedule": schedule,
        "lastRun": last.isoformat(timespec="seconds") if last else None,
        "lastStatus": _job_status(log_name),
    }


_LIVE_CACHE = {"at": 0.0, "body": None}
LIVE_CACHE_SECONDS = 15


@agents_live_bp.get("/agents/live")
def agents_live():
    """Live agent status. Cached for 15 seconds so the 5-second dashboard poll cannot pile up slow queries."""
    import time
    if _LIVE_CACHE["body"] is not None and time.time() - _LIVE_CACHE["at"] < LIVE_CACHE_SECONDS:
        return _LIVE_CACHE["body"]
    body = _agents_live_uncached()
    _LIVE_CACHE.update(at=time.time(), body=body)
    return body


def _agents_live_uncached():
    from pg import connect

    now = dt.datetime.now()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT MAX(quoted_at) FROM price_quotes")
        last_quote = cur.fetchone()[0]
        cur.execute("SELECT MAX(updated_at), COUNT(*) FILTER (WHERE updated_at > now() - interval '10 minutes') "
                    "FROM ollama_conviction")
        last_write, writes_10m = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM ollama_conviction WHERE updated_at::date = CURRENT_DATE")
        scored_today = cur.fetchone()[0]

    def naive(ts):
        return None if ts is None else ts.replace(tzinfo=None) if ts.tzinfo is None else ts.astimezone().replace(tzinfo=None)

    quote_t = naive(last_quote)
    write_t = naive(last_write)
    screener_n = _screener_running()

    def row(name, when, active, task):
        return {
            "name": name,
            "status": "active" if active else "idle",
            "lastActivity": when.isoformat(timespec="seconds") if when else None,
            "currentTask": task if active else None,
        }

    top15_t = _file_time(LOG_DIR / "top15_latest.json")
    backtest_t = _latest_file_time(LOG_DIR, ("hpe_backtest_*.json", "candidate_rules_*.json", "momentum_backtest_*.json"))
    validate_t = _latest_file_time(LOG_DIR, ("validate_*.json",))
    health_t = _log_time("healthcheck.log")
    backtest_n = _proc_running("hpe_backtest|candidate_rules_backtest|momentum_backtest")
    top15_running = _proc_running("db/top15_rule.py") > 0

    agents = [
        row("Price Fetcher", quote_t,
            bool(quote_t and now - quote_t < ACTIVE_WINDOW),
            "Refreshing live prices"),
        row("Analysis Engine (Ollama)", write_t,
            (writes_10m or 0) > 0 or bool(write_t and now - write_t < ACTIVE_WINDOW),
            f"Scoring stocks, {scored_today} scored today, {writes_10m or 0} rows saved in the last 10 min"),
        row("Screener Capture", _log_time("screener_schedule.log"),
            screener_n > 0,
            f"{screener_n} worker(s) capturing Screener pages"),
        row("Top 15 Ranker", top15_t, top15_running,
            "Ranking the universe by the momentum_only rule (not validated)"),
        row("Backtest Runner", backtest_t, backtest_n > 0,
            f"{backtest_n} backtest process(es) running; results in logs/harness"),
        row("Data Validation", validate_t, False,
            "Latest validation report in logs/harness (run on demand)"),
        row("Healthcheck Watchdog", health_t,
            bool(health_t and now - health_t < dt.timedelta(minutes=10)),
            "Checks Postgres, backend, frontend and Ollama every 5 min"),
    ]
    jobs = [
        job("Daily Close", "tools/harness/run_daily.py", "daily_close.log",
            "Mon-Fri 15:45 and 18:30"),
        job("Screener Refresh + Daily Pipeline", "tools/screener_refresh_schedule.sh; db/daily_pipeline.py",
            "daily_pipeline.log", "Mon-Fri 16:00 (then rebuild final table and Ollama top 60)"),
        job("US Capture", "db/capture_us_stocks.py", "us_capture.log", "Mon-Fri 16:00"),
        job("Top 15 Rule", "db/top15_rule.py", "top15_rule.log", "Mon-Fri 19:00"),
        job("Forward Log (score)", "db/forward_log.py score", "forward_log.log", "Daily 18:45"),
        job("Forward Snapshot", "db/forward_log.py snapshot", "forward_log.log", "1st of month 18:30"),
        job("Quality Snapshot", "db/snapshot_quality_scores.py", "quality_snapshot.log", "1st of month 18:00"),
        job("Weekly Model Picks", "db/weekly_nemotron.py", "weekly_nemotron.log",
            "Mon 20:00 (default model qwen2.5:7b)"),
        job("Gemma Weekly (stopped)", "db/weekly_nemotron.py (gemma)", str(Path.home() / "Library/Logs/portfolio/gemma-weekly-2300.out"),
            "Stopped by user on 1 Dec; launchd entry still loaded, not running"),
        job("Gemma Resume (one-off)", "db/weekly_nemotron.py (gemma resume)", str(Path.home() / "Library/Logs/portfolio/gemma-resume-2300.out"),
            "One-off 4 Nov 23:00 (past)"),
        job("Screener Refresh (one-off)", "tools/screener_refresh_schedule.sh", "screener_cron.log",
            "One-off 30 Oct 09:00 (past)"),
        job("Rebuild Close (one-off)", "tools/harness/rebuild_today_close.sh", str(Path.home() / "Library/Logs/portfolio/rebuild-close-1546.out"),
            "One-off 16 Nov 15:46 (past)"),
        job("Healthcheck", "tools/healthcheck/healthcheck.sh", "healthcheck.log", "Every 5 min"),
    ]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM securities")
        total = cur.fetchone()[0]
        cur.execute("""SELECT COUNT(DISTINCT security_id) FROM price_quotes
                       WHERE quoted_at > now() - interval '1 hour'""")
        quoted_1h = cur.fetchone()[0]
        cur.execute("SELECT MAX(trade_date) FROM prices_daily")
        last_close = cur.fetchone()[0]
        cur.execute("SELECT COUNT(DISTINCT security_id) FROM screener_pages WHERE as_of_date = CURRENT_DATE")
        pages_today = cur.fetchone()[0]
        cur.execute("""SELECT COUNT(DISTINCT security_id) FROM ollama_conviction
                       WHERE updated_at::date = CURRENT_DATE""")
        scored_today_n = cur.fetchone()[0]
        # last day on which (nearly) the whole universe was scored, not just the daily candidates
        cur.execute("""SELECT updated_at::date, COUNT(DISTINCT security_id) FROM ollama_conviction
                       GROUP BY 1 HAVING COUNT(DISTINCT security_id) >= 0.9 * %s
                       ORDER BY 1 DESC LIMIT 1""", (total,))
        full_row = cur.fetchone()
        last_full_score = full_row[0] if full_row else None
        cur.execute("SELECT COUNT(*) FROM stock_final WHERE data_status = 'incomplete'")
        incomplete = cur.fetchone()[0]
        cur.execute("""SELECT status, COUNT(DISTINCT security_id) FROM quality_scores
                       WHERE model_version = 'quality_rules_v2' GROUP BY status""")
        quality_by_status = dict(cur.fetchall())
        scored_quality = quality_by_status.get("scored", 0)
        insufficient_quality = quality_by_status.get("insufficient_data", 0)
        not_applicable_quality = quality_by_status.get("not_applicable", 0)
        scorable_quality = scored_quality + insufficient_quality

    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT MAX(event_time) FROM company_events")
        news_t = cur.fetchone()[0]
    news_t = naive(news_t)
    agents.append(row("News and Filings", news_t,
                      bool(news_t and now - news_t < dt.timedelta(days=1)),
                      "Latest company announcement loaded from Screener pages (not an AI summary)"))

    metrics = [
        {"label": "Live prices (last hour)", "value": f"{quoted_1h} / {total}",
         "state": "ok" if quoted_1h >= 0.95 * total else "warn"},
        {"label": "Latest daily close", "value": last_close.isoformat() if last_close else "none",
         "state": "ok" if last_close and last_close >= now.date() - dt.timedelta(days=4) else "warn"},
        {"label": "Screener pages today", "value": f"{pages_today} / {total}",
         "state": "ok" if pages_today >= 0.95 * total else "warn"},
        {"label": "Ollama last full score", "value": last_full_score.isoformat() if last_full_score else "none",
         "note": f"{scored_today_n} candidates re-scored today (daily run covers top 60 plus Top 15)",
         "state": "ok" if last_full_score and last_full_score >= now.date() - dt.timedelta(days=4) else "warn"},
        {"label": "Quality scored", "value": f"{scored_quality} / {scorable_quality}",
         "note": f"{insufficient_quality} insufficient data, {not_applicable_quality} not applicable (banks, NBFCs, insurers)",
         "state": "info"},
        {"label": "Incomplete stocks", "value": str(incomplete), "state": "warn" if incomplete else "ok"},
    ]
    return {"asOf": now.isoformat(timespec="seconds"), "agents": agents, "jobs": jobs, "metrics": metrics}


@agents_live_bp.get("/events/recent")
def events_recent(hours: int = 336, offset: int = 0, limit: int = 10, category: str = "All"):
    """Company announcements for stocks in the universe, newest first, paginated.

    Category filtering happens here, so each page is filtered correctly.
    Returns total (matching events in the window) and has_more for the 'Load more' button.
    """
    from pg import connect

    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT s.symbol, e.event_time, e.title, e.detail, e.link, f.day_change_pct,
                   x.summary, x.direction
            FROM company_events e
            JOIN securities s ON s.id = e.security_id
            LEFT JOIN stock_final f ON f.security_id = s.id
            LEFT JOIN event_summaries x ON x.security_id = e.security_id
                 AND x.event_time = e.event_time AND x.title = e.title
            WHERE e.event_time > now() - make_interval(hours => %s)
            ORDER BY e.event_time DESC
        """, (hours,))
        rows = cur.fetchall()

    items = [
        {"symbol": s, "time": t.isoformat(), "title": ti, "detail": d, "link": l,
         "category": _event_category(ti, d),
         "day_change": None if dc is None else float(dc),
         "ai_summary": summ, "ai_direction": direc}
        for s, t, ti, d, l, dc, summ, direc in rows
    ]
    if category and category != "All":
        items = [i for i in items if i["category"] == category]
    total = len(items)
    page = items[offset:offset + limit]
    return {
        "asOf": dt.datetime.now().isoformat(timespec="seconds"),
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + limit < total,
        "events": page,
    }


def _event_category(title: str, detail: str | None) -> str:
    """Filter category for the events card. Matches on the announcement wording."""
    text = f"{title} {detail or ''}".lower()
    if "dividend" in text:
        return "Dividends"
    if any(k in text for k in ("corporate action", "scheme of arrangement", "demerg", "split",
                                "bonus", "buy back", "buy-back", "buyback", "rights issue", "amalgamation")):
        return "Corp Action"
    if any(k in text for k in ("board meeting", "result", "quarter", "earnings")):
        return "Earnings"
    return "News"


@agents_live_bp.get("/agents/activity")
def agents_activity(limit: int = 40):
    """Real activity feed, newest first, built from what each agent actually wrote to the database."""
    from pg import connect

    events = []
    with connect() as conn, conn.cursor() as cur:
        # Analysis Engine (Ollama): each stock scored
        cur.execute("""
            SELECT s.symbol, o.updated_at, o.conviction_score, o.trend, o.recommendation
            FROM ollama_conviction o JOIN securities s ON s.id = o.security_id
            ORDER BY o.updated_at DESC LIMIT %s""", (limit,))
        for sym, t, score, trend, rec in cur.fetchall():
            events.append({"time": t, "agent": "Analysis Engine (Ollama)", "symbol": sym,
                           "message": f"Scored {sym}: conviction {float(score):.1f}, {trend or 'no trend'}, {rec or 'no call'}"})

        # Price Fetcher: quote batches grouped by minute and source
        cur.execute("""
            SELECT date_trunc('minute', quoted_at) AS m, source, COUNT(*) AS n
            FROM price_quotes WHERE quoted_at > now() - interval '2 days'
            GROUP BY 1, 2 ORDER BY 1 DESC LIMIT %s""", (limit,))
        for m, source, n in cur.fetchall():
            events.append({"time": m, "agent": "Price Fetcher", "symbol": None,
                           "message": f"Fetched {n} live prices from {source.replace('_', ' ')}"})

        # Screener Capture: pages stored
        cur.execute("""
            SELECT s.symbol, p.fetched_at FROM screener_pages p JOIN securities s ON s.id = p.security_id
            ORDER BY p.fetched_at DESC LIMIT %s""", (limit,))
        for sym, t in cur.fetchall():
            events.append({"time": t, "agent": "Screener Capture", "symbol": sym,
                           "message": f"Captured Screener page for {sym}"})

        # Daily Close: closes written for a day
        cur.execute("""
            SELECT trade_date, source, COUNT(*) FROM prices_daily
            WHERE source IN ('sheet_last_quote', 'yahoo_backfill') AND trade_date > CURRENT_DATE - 7
            GROUP BY 1, 2 ORDER BY 1 DESC LIMIT 10""")
        for d, source, n in cur.fetchall():
            events.append({"time": dt.datetime.combine(d, dt.time(15, 45)), "agent": "Daily Close", "symbol": None,
                           "message": f"Wrote {n} closes for {d.isoformat()} ({source.replace('_', ' ')})"})

        # Top 15 snapshot
        cur.execute("""
            SELECT snapshot_date, MAX(captured_at), COUNT(*) FROM top15_daily
            GROUP BY snapshot_date ORDER BY snapshot_date DESC LIMIT 5""")
        for d, t, n in cur.fetchall():
            events.append({"time": t, "agent": "Top 15 Snapshot", "symbol": None,
                           "message": f"Saved Top 15 ranking for {d.isoformat()} ({n} stocks)"})

        # Forward log: each monthly run recorded
        cur.execute("""
            SELECT as_of_date, MAX(created_at), COUNT(*) FROM signal_forward_log
            WHERE rule_id = 'value_roe_v1' GROUP BY as_of_date ORDER BY as_of_date DESC LIMIT 3""")
        for d, t, n in cur.fetchall():
            events.append({"time": t, "agent": "Forward Log", "symbol": None,
                           "message": f"Recorded value rule run for {d.isoformat()} ({n} calls)"})

    def naive(t):
        if t is None:
            return None
        return t.replace(tzinfo=None) if t.tzinfo is None else t.astimezone().replace(tzinfo=None)

    for e in events:
        e["time"] = naive(e["time"])
    events = [e for e in events if e["time"] is not None]
    events.sort(key=lambda e: e["time"], reverse=True)
    return {
        "asOf": dt.datetime.now().isoformat(timespec="seconds"),
        "events": [{**e, "time": e["time"].isoformat(timespec="seconds")} for e in events[:limit]],
    }


@agents_live_bp.get("/events/upcoming")
def events_upcoming(days: int = 30):
    """Upcoming results (board meeting) dates and dividend record dates from today to today + days."""
    from pg import connect

    days = max(1, min(days, 120))
    today = dt.date.today()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT s.symbol, u.event_type, u.event_date, u.source_title, u.link, u.amount_text
            FROM upcoming_events u
            JOIN securities s ON s.id = u.security_id
            WHERE u.event_date BETWEEN %s AND %s
            ORDER BY u.event_date, s.symbol, u.event_type
        """, (today, today + dt.timedelta(days=days)))
        rows = cur.fetchall()
    events = [{
        "symbol": sym, "event_type": etype, "event_date": d.isoformat(),
        "days_away": (d - today).days, "title": title, "link": link, "amount_text": amount,
    } for sym, etype, d, title, link, amount in rows]
    return {"asOf": dt.datetime.now().isoformat(timespec="seconds"), "count": len(events), "events": events}
