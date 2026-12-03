import os
"""Daily pipeline, run after the market close on weekdays (see crontab).

1. Rebuild the final table and quality scores from the stored Screener pages (db/refresh_final.py).
2. Refresh Ollama conviction for the candidates: top 60 by quality score plus the current Top 15.
   Uses the backend job API; if a job is already running, it attaches to that job and waits.
3. Save today's Top 15 into top15_daily, so the ranking can be checked forward later.

Usage: ./venv/bin/python db/daily_pipeline.py
"""
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

import psycopg

ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent
from dbconfig import TARGET
API = "http://localhost:8000"
TOP_QUALITY = 60
WAIT_LIMIT_S = 6 * 3600


def log(msg):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def _retry(fn, attempts=3, wait=20):
    """Retry a backend call when the connection drops (e.g. the backend is restarting or briefly hung)."""
    for i in range(1, attempts + 1):
        try:
            return fn()
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if i == attempts:
                raise
            log(f"backend call failed ({e}); retry {i} of {attempts - 1} in {wait}s")
            time.sleep(wait)


def get(path):
    def call():
        with urllib.request.urlopen(API + path, timeout=120) as r:
            return json.load(r)
    return _retry(call)


def post(path, body):
    def call():
        req = urllib.request.Request(API + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    return _retry(call)


def step_rebuild():
    log("step 1: rebuild final table and quality scores")
    rc = subprocess.call([sys.executable, str(ROOT / "db" / "refresh_final.py")], cwd=ROOT)
    if rc != 0:
        raise SystemExit(f"refresh_final failed with exit code {rc}")


def candidates():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.symbol FROM quality_scores q JOIN securities s ON s.id = q.security_id
                       WHERE q.model_version = 'quality_rules_v2' AND q.status = 'scored'
                       ORDER BY q.score DESC NULLS LAST LIMIT %s""", (TOP_QUALITY,))
        syms = {r[0] for r in cur.fetchall()}
    top = get("/api/top15/conviction").get("stocks", [])
    syms |= {s["symbol"] for s in top}
    return sorted(syms)


def step_ollama():
    syms = candidates()
    log(f"step 2: Ollama refresh for {len(syms)} candidates")
    job = post("/api/enrichment/conviction/start", {"symbols": syms})
    if not job.get("ok"):
        raise SystemExit(f"could not start Ollama job: {job}")
    job_id, waited = job["job_id"], 0
    while True:
        st = get(f"/api/enrichment/conviction/status/{job_id}")
        if st.get("state") != "running":
            break
        if waited > WAIT_LIMIT_S:
            raise SystemExit("Ollama job still running after the wait limit")
        time.sleep(30)
        waited += 30
    log(f"Ollama job {job_id}: state {st.get('state')}, saved {st.get('saved')} of {st.get('total')}, "
        f"failed {len(st.get('failed') or [])}")


def step_top15():
    log("step 3: save Top 15 snapshot")
    stocks = get("/api/top15/conviction").get("stocks", [])[:15]
    today = dt.date.today()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM top15_daily WHERE snapshot_date = %s", (today,))
        for rank, s in enumerate(stocks, 1):
            cur.execute("""INSERT INTO top15_daily (snapshot_date, rank, symbol, conviction_score, quality_score,
                           ollama_conviction, price) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (today, rank, s["symbol"], s.get("conviction_score"), s.get("quality_score"),
                         s.get("ollama_conviction"), s.get("price")))
        conn.commit()
    log(f"saved {len(stocks)} rows for {today}")


if __name__ == "__main__":
    step_rebuild()
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_ratings.py')], check=False)
    # The Ollama conviction step is off: conviction no longer affects the Top 15 ranking (quality_rules_v3).
    # Set RUN_OLLAMA_CONVICTION=1 to run it again.
    if os.environ.get("RUN_OLLAMA_CONVICTION") == "1":
        step_ollama()
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'harness'))
    from gate import check_before_close_snapshot
    allowed, msg = check_before_close_snapshot(dt.date.today())
    if allowed:
        step_top15()
    else:
        log(f'BLOCK Top 15 snapshot: {msg}')
    log("daily pipeline finished")
