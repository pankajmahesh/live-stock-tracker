"""Validate raw fundamentals in batches of 5. Flags, does not fix or score."""
import glob
import json
import os
import sqlite3

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "fundamentals")
DB = os.path.join(os.path.dirname(__file__), "portfolio.db")
BATCH = 5


def latest_file():
    return sorted(glob.glob(os.path.join(DATA_DIR, "fundamentals_*.json")))[-1]


def db_prices():
    c = sqlite3.connect(DB)
    rows = c.execute("SELECT symbol, current_price FROM stocks_master").fetchall()
    c.close()
    return {s: p for s, p in rows}


def check(s, db_price):
    flags, info = [], {}
    price = s.get("currentPrice") or s.get("regularMarketPrice")
    lo, hi = s.get("fiftyTwoWeekLow"), s.get("fiftyTwoWeekHigh")
    mcap = s.get("marketCap")

    if not price:
        flags.append("no live price")
    elif db_price and abs(price - db_price) / db_price > 0.05:
        flags.append(f"price differs from DB {db_price} by >5%")
    if lo and hi and price:
        if hi < lo:
            flags.append("52w high < low")
        elif not (lo * 0.98 <= price <= hi * 1.02):
            flags.append("price outside 52w range")
    if not mcap:
        flags.append("no market cap")
    elif price:
        shares = mcap / price
        info["implied_shares_cr"] = round(shares / 1e7, 1)
        if shares < 1e6:
            flags.append("implied share count too small")

    for k in ("returnOnEquity", "returnOnAssets", "profitMargins", "operatingMargins"):
        v = s.get(k)
        if v is not None and not (-1 <= v <= 1):
            flags.append(f"{k} out of range {v}")
    g = s.get("revenueGrowth")
    if g is not None and abs(g) > 2:
        flags.append(f"revenueGrowth implausible {g}")

    de = s.get("debtToEquity")
    if de is not None and de > 10:
        flags.append(f"debtToEquity {de} looks like % (x/100 = {de/100:.2f})")

    fcf, ocf = s.get("freeCashflow"), s.get("operatingCashflow")
    if fcf is not None and ocf is not None and fcf > ocf * 1.01:
        flags.append("FCF > operating cash flow")
    if fcf is None:
        flags.append("FCF missing")
    if s.get("returnOnEquity") is None:
        flags.append("ROE missing")
    if not s.get("sector"):
        flags.append("no sector")

    info.update({"price": price, "db_price": db_price, "roe": s.get("returnOnEquity"),
                 "fcf": fcf, "de": de, "sector": s.get("sector")})
    return flags, info


def main():
    data = json.load(open(latest_file(), encoding="utf-8"))
    prices = db_prices()
    stocks = data["stocks"]
    for b in range(0, len(stocks), BATCH):
        batch = stocks[b:b + BATCH]
        print(f"\n=== Batch {b // BATCH + 1}: {', '.join(x['symbol'] for x in batch)}")
        for s in batch:
            flags, info = check(s, prices.get(s["symbol"]))
            status = "PASS" if not flags else "FLAG"
            print(f"  {s['symbol']:12} {status}  price={info['price']} db={info['db_price']} "
                  f"roe={info['roe']} fcf={info['fcf']} de={info['de']} sector={info['sector']}")
            for f in flags:
                print(f"      - {f}")


if __name__ == "__main__":
    main()
