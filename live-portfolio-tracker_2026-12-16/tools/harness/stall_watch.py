"""Intraday watch on the live price feed. Run by the healthcheck every 5 minutes.

During NSE market hours (09:15 to 15:30 IST, weekdays), if no sheet quote has arrived for 15 minutes,
send one Telegram alert for that stall. Send one recovery message when quotes resume. State lives in
logs/harness/stall_state.json, so a long stall does not repeat the alert every 5 minutes.
"""
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "db"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg  # noqa: E402

from alert import send_alert  # noqa: E402
from dbconfig import TARGET  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
STATE = ROOT / "logs" / "harness" / "stall_state.json"
STALE_AFTER = dt.timedelta(minutes=15)


def in_market(now: dt.datetime) -> bool:
    return now.weekday() < 5 and dt.time(9, 15) <= now.time() <= dt.time(15, 30)


def main() -> int:
    now = dt.datetime.now(IST)
    state = json.loads(STATE.read_text()) if STATE.exists() else {"stalled": False}
    if not in_market(now):
        return 0
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT MAX(quoted_at) FROM price_quotes")
        last = cur.fetchone()[0]
    age = now - last.astimezone(IST) if last else None
    stalled = age is None or age > STALE_AFTER
    if stalled and not state.get("stalled"):
        msg = f"Price feed stalled: last sheet quote {last:%d %b %H:%M} IST, {int(age.total_seconds() // 60)} min ago."
        sent = send_alert(msg)
        print(f"stall alert {'sent' if sent else 'not sent'}: {msg}")
        state = {"stalled": True, "since": now.isoformat()}
    elif not stalled and state.get("stalled"):
        sent = send_alert(f"Price feed recovered at {now:%H:%M} IST.")
        print(f"recovery alert {'sent' if sent else 'not sent'}")
        state = {"stalled": False}
    else:
        print(f"feed {'stalled (already alerted)' if stalled else 'ok'}, last quote {last}")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    sys.exit(main())
