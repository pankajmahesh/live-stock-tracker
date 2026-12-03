"""Backfill missing daily closes into prices_daily from Yahoo Finance (NSE .NS tickers).

Only inserts (security_id, trade_date) pairs that do not exist yet. Existing rows are never changed.
Rows get source = 'yahoo_backfill' so they can be told apart later.

Usage: ./venv/bin/python db/backfill_daily_closes.py 2026-10-12 2026-10-16
"""
import datetime as dt
import sys

import psycopg
import yfinance as yf

from dbconfig import TARGET
BATCH = 100


def main(start: str, end: str):
    start_d = dt.date.fromisoformat(start)
    end_d = dt.date.fromisoformat(end) + dt.timedelta(days=1)  # yfinance end is exclusive
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol FROM securities ORDER BY symbol")
        sid_by_sym = {s: i for i, s in cur.fetchall()}
        cur.execute("SELECT security_id, trade_date FROM prices_daily WHERE trade_date BETWEEN %s AND %s",
                    (start_d, end_d - dt.timedelta(days=1)))
        have = set(cur.fetchall())

    symbols = list(sid_by_sym)
    rows, misses = [], []
    for i in range(0, len(symbols), BATCH):
        chunk = symbols[i:i + BATCH]
        tickers = [f"{s}.NS" for s in chunk]
        data = yf.download(tickers, start=start_d.isoformat(), end=end_d.isoformat(),
                           interval="1d", auto_adjust=False, progress=False, group_by="ticker", threads=True)
        for sym in chunk:
            key = f"{sym}.NS"
            try:
                frame = data[key] if len(tickers) > 1 else data
            except KeyError:
                misses.append(sym)
                continue
            got = 0
            for ts, r in frame.iterrows():
                close = r.get("Close")
                if close is None or close != close or close <= 0:  # NaN or non-positive
                    continue
                d = ts.date()
                sid = sid_by_sym[sym]
                if (sid, d) in have:
                    continue
                rows.append((sid, d, float(r["Open"]) if r.get("Open") == r.get("Open") else None,
                             float(r["High"]) if r.get("High") == r.get("High") else None,
                             float(r["Low"]) if r.get("Low") == r.get("Low") else None,
                             float(close),
                             int(r["Volume"]) if r.get("Volume") == r.get("Volume") else None))
                got += 1
            if got == 0:
                misses.append(sym)

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.executemany("""INSERT INTO prices_daily (security_id, trade_date, open_price, high_price, low_price,
                           close_price, volume, source) VALUES (%s, %s, %s, %s, %s, %s, %s, 'yahoo_backfill')
                           ON CONFLICT (security_id, trade_date) DO NOTHING""", rows)
        conn.commit()
        cur.execute("SELECT trade_date, COUNT(*) FROM prices_daily WHERE trade_date BETWEEN %s AND %s "
                    "GROUP BY 1 ORDER BY 1", (start_d, end_d - dt.timedelta(days=1)))
        counts = cur.fetchall()
    print(f"inserted {len(rows)} rows; stocks with no data from Yahoo: {len(misses)}")
    for d, n in counts:
        print(f"  {d}: {n} stocks")
    if misses:
        print("  no data:", ", ".join(sorted(set(misses))[:60]))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
