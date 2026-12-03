"""Daily price history (split and dividend adjusted, so returns are not distorted by corporate actions) (3 years) from yfinance for every security, stored in prices_daily.
Source tag 'yfinance'. Re-running updates existing days. Pacing: one stock at a time, a pause between stocks.
Usage: python db/fetch_price_history.py [--period 3y] [--sleep 0.6] [--limit N]
"""
import argparse
import sys
import time

import psycopg
import yfinance as yf

from dbconfig import TARGET


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", default="3y")
    ap.add_argument("--sleep", type=float, default=0.6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--symbols", default="", help="comma-separated symbols (default: all)")
    args = ap.parse_args()
    stats = {"stocks": 0, "rows": 0, "no_history": 0}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        if args.symbols:
            wanted = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
            cur.execute("SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS') FROM securities WHERE symbol = ANY(%s) ORDER BY symbol", (wanted,))
        else:
            cur.execute("SELECT id, symbol, COALESCE(yahoo_ticker, symbol || '.NS') FROM securities ORDER BY symbol")
        todo = cur.fetchall()
        if args.limit:
            todo = todo[: args.limit]
        for i, (sid, sym, yahoo) in enumerate(todo, 1):
            try:
                hist = yf.Ticker(yahoo).history(period=args.period, auto_adjust=True)
            except Exception as e:
                hist = None
                print(f"{sym}: error {str(e)[:80]}", flush=True)
            if hist is None or hist.empty:
                stats["no_history"] += 1
            else:
                rows = [(sid, idx.date(), float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"]),
                         int(r["Volume"]), "yfinance") for idx, r in hist.iterrows()
                        if r["Close"] > 0]
                cur.executemany("""INSERT INTO prices_daily (security_id, trade_date, open_price, high_price, low_price,
                                       close_price, volume, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (security_id, trade_date) DO UPDATE SET open_price = EXCLUDED.open_price,
                                       high_price = EXCLUDED.high_price, low_price = EXCLUDED.low_price,
                                       close_price = EXCLUDED.close_price, volume = EXCLUDED.volume,
                                       source = EXCLUDED.source""", rows)
                stats["rows"] += len(rows)
                stats["stocks"] += 1
            if i % 50 == 0:
                conn.commit()
                print(f"{i}/{len(todo)} {stats}", flush=True)
            time.sleep(args.sleep)
        conn.commit()
    print("done", stats, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
