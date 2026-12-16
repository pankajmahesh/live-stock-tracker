"""Alert once when the local price feed stalls during NSE market hours."""
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "db"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import psycopg
from alert import send_alert
from dbconfig import TARGET

IST = ZoneInfo("Asia/Kolkata")
STATE = ROOT / "logs" / "harness" / "stall_state.json"
STALE_AFTER = dt.timedelta(minutes=15)


def in_market(now: dt.datetime) -> bool:
    return now.weekday() < 5 and dt.time(9, 15) <= now.time() <= dt.time(15, 30)


def main() -> int:
    now = dt.datetime.now(IST)
    if not in_market(now):
        return 0
    state = json.loads(STATE.read_text()) if STATE.exists() else {"stalled": False}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT MAX(quoted_at) FROM price_quotes")
        last = cur.fetchone()[0]
    age = now - last.astimezone(IST) if last else None
    stalled = age is None or age > STALE_AFTER
    if stalled and not state.get("stalled"):
        message = f"Price feed stalled: last quote {last:%d %b %H:%M} IST."
        send_alert(message)
        state = {"stalled": True, "since": now.isoformat()}
    elif not stalled and state.get("stalled"):
        send_alert(f"Price feed recovered at {now:%H:%M} IST.")
        state = {"stalled": False}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
