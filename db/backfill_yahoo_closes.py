"""Backfill daily closes from Yahoo Finance for sessions that have no stored close.

Only dates given on the command line are written, and only where Yahoo has a close.
Existing rows are never changed (ON CONFLICT DO NOTHING). Source is 'yahoo_backfill'.
Usage: ./venv/bin/python db/backfill_yahoo_closes.py 2026-11-12 2026-11-13
"""
import sys
import datetime as dt

import psycopg
import yfinance as yf

from dbconfig import TARGET


def main(days: list[dt.date]) -> None:
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS') FROM securities WHERE COALESCE(is_active, true)")
        pairs = cur.fetchall()
    start, end = min(days), max(days) + dt.timedelta(days=1)
    data = yf.download([t for _, _, t in pairs], start=start.isoformat(), end=end.isoformat(),
                       progress=False, auto_adjust=False, group_by="ticker", threads=True)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        for day in days:
            n = 0
            for sid, sym, ticker in pairs:
                try:
                    s = data[ticker]["Close"].dropna()
                except Exception:
                    continue
                if s.empty:
                    continue
                row = s[s.index.date == day]
                if row.empty:
                    continue
                cur.execute("""INSERT INTO prices_daily (security_id, trade_date, close_price, source)
                               VALUES (%s, %s, %s, 'yahoo_backfill') ON CONFLICT (security_id, trade_date) DO NOTHING""",
                            (sid, day, float(row.iloc[0])))
                n += cur.rowcount
            print(f"{day}: inserted {n} closes from Yahoo", flush=True)
        conn.commit()


if __name__ == "__main__":
    main([dt.date.fromisoformat(a) for a in sys.argv[1:]])
