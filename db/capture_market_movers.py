"""Store the Tickertape homepage stock lists (gainers, losers, active, approaching high and low).

One request per list type, every 30 minutes (launchd job com.portfolio.market-movers).
Source is an internal Tickertape endpoint, so the data is for research only.
Usage: ./venv/bin/python db/capture_market_movers.py
"""
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assets"))
from pg import pg_url  # noqa: E402

API = "https://analyze.api.tickertape.in/homepage/stocks"
TYPES = ["gainers", "losers", "active", "approachingHigh", "approachingLow"]
COUNT = 5


def fetch(list_type: str) -> list:
    q = urllib.parse.urlencode({"universe": "LargeCap", "type": list_type, "count": COUNT, "offset": 0})
    with urllib.request.urlopen(f"{API}?{q}", timeout=30) as r:
        data = json.loads(r.read()).get("data") or {}
    return data.get(list_type) or []


def num(v):
    return None if v is None else float(v)


def main() -> int:
    captured = datetime.now(timezone.utc)
    saved = 0
    with psycopg.connect(pg_url()) as conn:
        for lt in TYPES:
            for rank, it in enumerate(fetch(lt), 1):
                conn.execute("""INSERT INTO market_movers_snapshots
                    (captured_at, list_type, rank, sid, ticker, name, sector, price, change_pct, away_pct, turnover)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (captured, lt, rank, it.get("sid"), it.get("ticker"), it.get("name"), it.get("sector"),
                     num(it.get("price")), num(it.get("change")), num(it.get("away")), num(it.get("turnover"))))
                saved += 1
        conn.commit()
    print(f"{captured:%Y-%m-%d %H:%M} UTC saved {saved} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
