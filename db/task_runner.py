"""Scheduler activity, retry queue and daily harness run.

Three jobs share one database:
- job_runs:    every wrapped job writes a start row and an ok or failed row.
- task_queue:  a failed database write is queued and retried with backoff (1, 5, 30 minutes).
               After 3 failed attempts the task is marked failed and the harness reports it.
- harness_runs: the harness runs once a day after the close and stores its result.

Usage:
    ./venv/bin/python db/task_runner.py run  <script.py> [args...]   # run a script; queue it if it fails
    ./venv/bin/python db/task_runner.py tick                         # process due retries, run daily harness
    ./venv/bin/python db/task_runner.py status                       # show queue and recent job runs

This file has no AI dependency. Nothing here calls a model. The AI layer, which lives outside
this project folder, may read the tables written here, but the project never needs it to run.
"""
import datetime as dt
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "db"))
sys.path.insert(0, str(ROOT / "tools" / "harness"))

import psycopg  # noqa: E402

from dbconfig import TARGET  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
BACKOFF_MINUTES = (1, 5, 30)   # wait after attempt 1, 2, 3
MAX_ATTEMPTS = 3
HARNESS_AFTER = dt.time(16, 0)  # IST; the daily close runs at 15:45


def _conn():
    return psycopg.connect(TARGET, autocommit=True)


@contextmanager
def job(name: str):
    """Record a job run. Re-raises the exception after recording it."""
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO job_runs (job) VALUES (%s) RETURNING id", (name,))
        run_id = cur.fetchone()[0]
    try:
        yield run_id
    except Exception as exc:
        _finish(run_id, "failed", str(exc)[:500])
        raise
    else:
        _finish(run_id, "ok", None)


def _finish(run_id: int, status: str, message):
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE job_runs SET finished_at = now(), status = %s, message = %s WHERE id = %s",
                    (status, message, run_id))


def enqueue(task: str, payload: dict, error: str) -> int:
    """Queue a failed write for retry. The first retry is due after the first backoff step."""
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO task_queue (task, payload, status, attempts, max_attempts, next_try_at, last_error)
                       VALUES (%s, %s, 'queued', 1, %s, now() + make_interval(mins => %s), %s) RETURNING id""",
                    (task, json.dumps(payload), MAX_ATTEMPTS, BACKOFF_MINUTES[0], error[:500]))
        return cur.fetchone()[0]


def run_script(script: str, args: list[str]) -> int:
    """Run a script in the project. Queue it for retry if it exits non-zero."""
    path = ROOT / script
    payload = {"script": script, "args": args}
    with job(f"script:{path.name}") as _:
        proc = subprocess.run([sys.executable, str(path), *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=21600)
        sys.stdout.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]
            enqueue("script", payload, f"exit {proc.returncode}: {tail[0]}")
            raise RuntimeError(f"{script} exited {proc.returncode}; queued for retry")
    return 0


def _handle(task: str, payload: dict) -> None:
    """Re-run one queued task. Raises on failure."""
    if task == "script":
        proc = subprocess.run([sys.executable, str(ROOT / payload["script"]), *payload.get("args", [])],
                              cwd=ROOT, capture_output=True, text=True, timeout=21600)
        if proc.returncode != 0:
            raise RuntimeError(f"exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-300:]}")
        return
    raise RuntimeError(f"no handler for task '{task}'")


def process_due(limit: int = 50) -> dict:
    """Run every queued task whose retry time has come."""
    done = failed = retried = 0
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, task, payload, attempts, max_attempts FROM task_queue
                       WHERE status = 'queued' AND next_try_at <= now()
                       ORDER BY next_try_at LIMIT %s""", (limit,))
        due = cur.fetchall()
    for tid, task, payload, attempts, max_attempts in due:
        try:
            _handle(task, payload)
            _set_task(tid, "done", attempts, None)
            done += 1
        except Exception as exc:
            attempts += 1
            if attempts >= max_attempts:
                _set_task(tid, "failed", attempts, str(exc))
                failed += 1
            else:
                wait = BACKOFF_MINUTES[min(attempts - 1, len(BACKOFF_MINUTES) - 1)]
                _set_task(tid, "queued", attempts, str(exc), wait_minutes=wait)
                retried += 1
    return {"due": len(due), "done": done, "retried": retried, "failed": failed}


def _set_task(tid: int, status: str, attempts: int, error, wait_minutes: int | None = None):
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE task_queue SET status = %s, attempts = %s, last_error = %s, updated_at = now(),
                       next_try_at = now() + make_interval(mins => %s) WHERE id = %s""",
                    (status, attempts, None if error is None else str(error)[:500], wait_minutes or 0, tid))


def harness_if_due(now: dt.datetime | None = None) -> str:
    """Run the harness once per day after 16:00 IST and store the result in harness_runs."""
    now = now or dt.datetime.now(IST)
    if now.time() < HARNESS_AFTER:
        return "before harness time"
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM harness_runs WHERE run_at::date = %s::date", (now.date(),))
        if cur.fetchone():
            return "harness already ran today"
    import validate  # tools/harness/validate.py
    with job("harness") as _:
        results = validate.run_checks()
        counts = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "WARN", "FAIL")}
        with _conn() as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO harness_runs (pass_count, warn_count, fail_count, checks)
                           VALUES (%s, %s, %s, %s)""",
                        (counts["PASS"], counts["WARN"], counts["FAIL"], json.dumps(results)))
    return f"harness: {counts['PASS']} pass, {counts['WARN']} warn, {counts['FAIL']} fail"


def status() -> None:
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT status, count(*) FROM task_queue GROUP BY status ORDER BY status")
        print("queue:", dict(cur.fetchall()) or "empty")
        cur.execute("""SELECT job, started_at, status, message FROM job_runs
                       ORDER BY started_at DESC LIMIT 10""")
        for row in cur.fetchall():
            print(row)


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("run", "tick", "status"):
        print(__doc__)
        return 2
    if argv[0] == "run":
        if len(argv) < 2:
            print("usage: run <script.py> [args...]")
            return 2
        try:
            return run_script(argv[1], argv[2:])
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            return 1
    if argv[0] == "tick":
        print("retries:", process_due())
        print(harness_if_due())
        return 0
    status()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
