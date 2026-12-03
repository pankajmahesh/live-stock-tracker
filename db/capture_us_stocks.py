"""Capture US stock fundamentals for the US watchlist (data/us/tickers.txt).

Same pattern as the Screener capture: save the raw page for each ticker and day, then parse it into fields.
Order: TradingView symbol page (NASDAQ, then NYSE), then Yahoo Finance via yfinance as the fallback.
Raw pages go to us_pages_raw, parsed fields to us_fundamentals. A ticker already captured today is skipped.

Usage:
    ./venv/bin/python db/capture_us_stocks.py            # all tickers in the watchlist
    ./venv/bin/python db/capture_us_stocks.py NVDA AAPL  # only these tickers
"""
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import psycopg
import requests

from dbconfig import TARGET

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST = ROOT / "data" / "us" / "tickers.txt"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
PAUSE_SECONDS = 5  # between TradingView requests, to keep the load low


def tv_fields(html: str) -> dict | None:
    """Pull the fundamentals from the embedded JSON of a TradingView symbol page. None if the page has no data."""
    def grab(key):
        m = re.search(r'"' + key + r'"\s*:\s*("(?:[^"\\]|\\.)*"|-?[0-9.eE+-]+|null)', html)
        if not m or m.group(1) == "null":
            return None
        return json.loads(m.group(1))

    cap = grab("market_cap_basic")
    pe = grab("price_earnings_ttm")
    if cap is None and pe is None:
        return None
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    company = grab("short_description") or (title.group(1).split(" Stock Price")[0] if title else None)
    return {
        "company": company,
        "sector": grab("sector"),
        "price": grab("close"),
        "market_cap_usd": cap,
        "pe_ttm": pe,
        "eps_ttm": grab("earnings_per_share_basic_ttm"),
        "dividend_yield_pct": grab("dividend_yield_recent"),
    }


def fetch_tradingview(ticker: str):
    """Return (url, html, fields) from the first exchange whose page has data, or None."""
    for exchange in ("NASDAQ", "NYSE"):
        url = f"https://www.tradingview.com/symbols/{exchange}-{ticker}/"
        try:
            r = requests.get(url, headers=UA, timeout=30)
        except requests.RequestException:
            continue
        time.sleep(PAUSE_SECONDS)
        if r.status_code != 200:
            continue
        fields = tv_fields(r.text)
        if fields:
            fields["exchange"] = exchange
            return url, r.text, fields
    return None


def fetch_yahoo(ticker: str):
    """Return (url, raw_json, fields) from Yahoo Finance via yfinance, or None."""
    import yfinance as yf

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        return None
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if not info or (price is None and info.get("marketCap") is None):
        return None
    fields = {
        "company": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"),
        "exchange": info.get("exchange"),
        "price": price,
        "market_cap_usd": info.get("marketCap"),
        "pe_ttm": info.get("trailingPE"),
        "eps_ttm": info.get("trailingEps"),
        "dividend_yield_pct": (info.get("dividendYield") * 100) if info.get("dividendYield") is not None else None,
    }
    raw = json.dumps({k: v for k, v in info.items() if isinstance(v, (str, int, float, type(None)))}, default=str)
    return f"https://finance.yahoo.com/quote/{ticker}", raw, fields


def main(tickers: list[str]) -> None:
    today = dt.date.today()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT ticker FROM us_fundamentals WHERE as_of_date = %s", (today,))
        done = {r[0] for r in cur.fetchall()}
        for ticker in tickers:
            if ticker in done:
                print(f"{ticker}: already captured today", flush=True)
                continue
            got = fetch_tradingview(ticker)
            source = "tradingview"
            if got is None:
                got = fetch_yahoo(ticker)
                source = "yahoo"
            if got is None:
                print(f"{ticker}: no data from TradingView or Yahoo", flush=True)
                continue
            url, raw, f = got
            cur.execute(
                """INSERT INTO us_pages_raw (ticker, as_of_date, source, url, page_html)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (ticker, as_of_date, source) DO UPDATE SET page_html = EXCLUDED.page_html,
                       url = EXCLUDED.url, fetched_at = now()""",
                (ticker, today, source, url, raw),
            )
            cur.execute(
                """INSERT INTO us_fundamentals (ticker, as_of_date, company, sector, exchange, price, market_cap_usd,
                       pe_ttm, eps_ttm, dividend_yield_pct, source)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (ticker, as_of_date) DO UPDATE SET company = EXCLUDED.company, sector = EXCLUDED.sector,
                       exchange = EXCLUDED.exchange, price = EXCLUDED.price, market_cap_usd = EXCLUDED.market_cap_usd,
                       pe_ttm = EXCLUDED.pe_ttm, eps_ttm = EXCLUDED.eps_ttm,
                       dividend_yield_pct = EXCLUDED.dividend_yield_pct, source = EXCLUDED.source, fetched_at = now()""",
                (ticker, today, f["company"], f["sector"], f["exchange"], f["price"], f["market_cap_usd"],
                 f["pe_ttm"], f["eps_ttm"], f["dividend_yield_pct"], source),
            )
            conn.commit()
            print(f"{ticker}: {source}, price {f['price']}, market cap {f['market_cap_usd']}", flush=True)


if __name__ == "__main__":
    tickers = [t.upper() for t in sys.argv[1:]] or WATCHLIST.read_text().strip().split(",")
    main(tickers)
