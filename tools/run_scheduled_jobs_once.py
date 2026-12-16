"""Run every locally registered scheduler job once, sequentially, for verification.

Use BACKEND_INTERNAL_URL to point scheduled HTTP calls at the local backend.
This tool does not alter schedules; it only invokes each currently registered
function one time and prints a compact result per job.
"""
from __future__ import annotations

import json
import logging

from scheduler import get_scheduler, start_scheduler, stop_scheduler


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    if not start_scheduler({}):
        print(json.dumps({"ok": False, "error": "scheduler registration failed"}))
        return 1
    scheduler = get_scheduler()
    scheduler.pause()
    jobs = list(scheduler.get_jobs())
    stop_scheduler()
    for item in jobs:
        try:
            result = item.func(*item.args, **item.kwargs)
            print(json.dumps({"id": item.id, "name": item.name, "result": result}, default=str), flush=True)
        except Exception as exc:  # continue so every job is verified
            print(json.dumps({"id": item.id, "name": item.name, "error": str(exc)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
