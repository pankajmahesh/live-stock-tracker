"""Weekly nemotron-3-super run on the candidate set, plus a weekly snapshot of its picks.

Universe: every stock with a quality score (815). Full run each week (about 20% of the monthly allowance).
Each weekly run is stored as a new run_at, so scores can be compared over time. Picks are stored
with the pick date, so the forward test accumulates one set per week.
Key: read from ~/.config/stockscreener/ollama_cloud_key (chmod 600), not from the environment.
Usage: ./venv/bin/python db/weekly_nemotron.py
"""
import asyncio
import datetime as dt
import os
import sys

import psycopg

sys.path.insert(0, "assets")
sys.path.insert(0, "db")
# The engine reads OLLAMA_URL and OLLAMA_API_KEY when it is imported, so set them before the import.
os.environ.setdefault("OLLAMA_URL", "http://localhost:11434")
# Cap the context window so the local model stays well under 20 GB of memory (default is 128K).
os.environ.setdefault("OLLAMA_NUM_CTX", "8192")
# The cloud key is optional. Without it the job runs the local model only.
try:
    with open(os.path.expanduser("~/.config/stockscreener/ollama_cloud_key")) as _f:
        os.environ["OLLAMA_API_KEY"] = _f.read().strip()
except FileNotFoundError:
    pass
from ollama_conviction_engine import analyze_stock_conviction  # noqa: E402
from pg_stocks import enrich_rows  # noqa: E402
import model_picks  # noqa: E402

from dbconfig import TARGET
# WEEKLY_MODEL overrides the model, e.g. a local Ollama model when cloud quota is used up. Picks are stored under this name.
MODEL = os.environ.get("WEEKLY_MODEL", "qwen2.5:7b")  # local default; gemma4:26b was stopped by user (memory)
KEY_FILE = os.path.expanduser("~/.config/stockscreener/ollama_cloud_key")


def load_key():
    try:
        with open(KEY_FILE) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def ai_reachable() -> bool:
    """True if the model server answers. The rest of the system never depends on this."""
    import urllib.request
    base = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def candidates():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.symbol FROM quality_scores q JOIN securities s ON s.id=q.security_id
                       WHERE q.model_version='quality_rules_v2' AND q.status='scored'
                       ORDER BY s.symbol""")
        return [r[0] for r in cur.fetchall()]


async def run():
    if not ai_reachable() and not load_key():
        print("AI layer not reachable and no cloud key: weekly picks skipped (core data is unaffected)", flush=True)
        return 0
    key = load_key()
    if key:
        os.environ["OLLAMA_API_KEY"] = key
        os.environ.setdefault("OLLAMA_URL", "https://ollama.com")
    syms = candidates()
    # Resume: skip stocks already scored successfully by this model since the run they belong to started.
    # RESUME_SINCE (e.g. "2026-11-03 22:43+05:30") names that start; without it, only today's rows count.
    since = os.environ.get("RESUME_SINCE")
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        if since:
            cur.execute("""SELECT DISTINCT symbol FROM ollama_model_compare
                           WHERE model=%s AND status='success' AND run_at >= %s""", (MODEL, since))
        else:
            cur.execute("""SELECT DISTINCT symbol FROM ollama_model_compare
                           WHERE model=%s AND status='success' AND run_at::date=CURRENT_DATE""", (MODEL,))
        done_today = {r[0] for r in cur.fetchall()}
    syms = [s for s in syms if s not in done_today]
    print(f"resuming: {len(done_today)} already scored in this run, {len(syms)} left", flush=True)
    stocks = enrich_rows(syms)
    ok = 0
    for st in stocks:
        try:
            r = await analyze_stock_conviction(
                st["symbol"], st.get("price") or 0, st.get("day_change") or 0,
                st.get("high_52w") or 0, st.get("low_52w") or 0, st.get("volume") or 0,
                st.get("market_cap"), model=MODEL, fundamentals=st.get("fundamentals"), technicals=st.get("technicals"))
        except Exception as e:
            r = {"status": f"error: {e}"}
        status = r.get("status", "unknown")
        if status.startswith(("error_402", "error_429")):
            print(f"stopping: cloud quota or rate limit reached ({status}) at {st['symbol']}", flush=True)
            break
        conv = r.get("conviction") if status == "success" else None
        with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO ollama_model_compare (symbol, model, conviction, trend, verdict, status, live_conviction)
                           VALUES (%s,%s,%s,%s,%s,%s,(SELECT o.conviction_score FROM ollama_conviction o
                               JOIN securities s ON s.id=o.security_id WHERE s.symbol=%s))""",
                        (st["symbol"], MODEL, conv, r.get("trend"), r.get("verdict"), status, st["symbol"]))
            conn.commit()
        ok += status == "success"
    print(f"{dt.date.today()} weekly {MODEL}: {ok}/{len(stocks)} successful", flush=True)
    return ok


def snapshot_picks():
    """Store this week's top 15 nemotron picks for the forward test (latest score per stock)."""
    with psycopg.connect(TARGET) as conn:
        cur = conn.cursor()
        pick_date = dt.date.today()  # one set per weekly run; prices are the last close on or before this date
        cur.execute("""SELECT s.id, s.symbol, c.conviction FROM (
                         SELECT DISTINCT ON (symbol) symbol, conviction FROM ollama_model_compare
                         WHERE model=%s AND status='success' AND conviction IS NOT NULL
                         ORDER BY symbol, run_at DESC) c
                       JOIN securities s ON s.symbol=c.symbol
                       ORDER BY c.conviction DESC, s.symbol LIMIT 15""", (MODEL,))
        rows = [(sid, sym, float(cv)) for sid, sym, cv in cur.fetchall()]
        model_picks.write_picks(cur, MODEL, pick_date, rows)
        conn.commit()
    print(f"picks saved for {MODEL} on {pick_date}", flush=True)


if __name__ == "__main__":
    # Picks come from the latest successful scores, which can be older runs. Only save a set when this run scored something,
    # otherwise a failed run (for example a quota error) would copy the previous week's picks under today's date.
    if asyncio.run(run()) > 0:
        snapshot_picks()
    else:
        print(f"no successful scores today; picks NOT saved for {dt.date.today()}", flush=True)
