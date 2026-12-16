"""Headline ratios from the top of each screener.in company page (market cap, price, P/E, ROE, ROCE, debt...).
These are the single source for ROE and ROCE. Parsed from <ul id="top-ratios"> on the consolidated page
(standalone page as fallback). One request at a time, pause between requests, cache per day.
Stops on HTTP 403 or 429, or after 5 failures in a row.
Usage: python db/fetch_screener_top_ratios.py [--symbols A,B] [--sleep 4]
"""
import argparse
import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import time

import psycopg
import requests

from dbconfig import TARGET
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.path.join(ROOT, "data", "screener_top")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) PortfolioResearch/1.0 (personal use)"


def num(text):
    if text is None:
        return None
    t = htmllib.unescape(text).replace("₹", "").replace(",", "").replace("Cr.", "").replace("%", "").strip()
    m = re.search(r"-?\d+(\.\d+)?", t)
    return float(m.group(0)) if m else None


def parse_top(page):
    m = re.search(r'<ul[^>]*id="top-ratios"[^>]*>(.*?)</ul>', page, re.S)
    if not m:
        return None
    out = {}
    for li in re.findall(r"<li[^>]*>(.*?)</li>", m.group(1), re.S):
        name = re.search(r'name">(.*?)</span>', li, re.S)
        value = re.search(r'number">(.*?)</span>', li, re.S)
        if name and value:
            label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", name.group(1))).strip()
            out[label] = re.sub(r"<[^>]+>", " ", value.group(1))
    return out or None


def fetch(s, symbol):
    for suffix in ("consolidated/", ""):
        url = f"https://www.screener.in/company/{symbol}/{suffix}"
        r = s.get(url, timeout=30)
        if r.status_code in (403, 429):
            raise PermissionError(r.status_code)
        if r.status_code == 200:
            top = parse_top(r.text)
            if top:
                return url, top
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="")
    ap.add_argument("--sleep", type=float, default=4.0)
    args = ap.parse_args()
    os.makedirs(CACHE, exist_ok=True)
    today = dt.date.today()
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "text/html"})
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        if args.symbols:
            cur.execute("SELECT id, symbol FROM securities WHERE symbol = ANY(%s) ORDER BY symbol",
                        ([x.strip().upper() for x in args.symbols.split(",") if x.strip()],))
        else:
            cur.execute("SELECT id, symbol FROM securities ORDER BY symbol")
        todo = cur.fetchall()
        stats = {"stored": 0, "not_found": 0, "cached": 0}
        failures = 0
        for sid, sym in todo:
            path = os.path.join(CACHE, f"{sym}.json")
            if os.path.exists(path) and json.load(open(path))["run_date"] == today.isoformat():
                doc = json.load(open(path))
                stats["cached"] += 1
            else:
                try:
                    url, top = fetch(s, sym)
                except PermissionError as e:
                    print(f"STOP: HTTP {e} from screener.in at {sym}", flush=True)
                    break
                except requests.RequestException:
                    url, top = None, None
                doc = {"symbol": sym, "run_date": today.isoformat(), "url": url, "top": top}
                json.dump(doc, open(path, "w"), indent=1)
                time.sleep(args.sleep)
            if not doc.get("top"):
                stats["not_found"] += 1
                failures += 1
                if failures >= 5:
                    print("STOP: 5 failures in a row", flush=True)
                    break
                continue
            failures = 0
            t = doc["top"]
            cur.execute("""INSERT INTO screener_top_ratios (security_id, as_of_date, market_cap_cr, current_price, stock_pe,
                               industry_pe, book_value, price_to_book, roe_pct, roce_pct, roic_pct, debt_cr, promoter_pct, url)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (security_id, as_of_date) DO UPDATE SET market_cap_cr=EXCLUDED.market_cap_cr,
                               current_price=EXCLUDED.current_price, stock_pe=EXCLUDED.stock_pe, industry_pe=EXCLUDED.industry_pe,
                               book_value=EXCLUDED.book_value, price_to_book=EXCLUDED.price_to_book, roe_pct=EXCLUDED.roe_pct,
                               roce_pct=EXCLUDED.roce_pct, roic_pct=EXCLUDED.roic_pct, debt_cr=EXCLUDED.debt_cr,
                               promoter_pct=EXCLUDED.promoter_pct, url=EXCLUDED.url, fetched_at=now()""",
                        (sid, today, num(t.get("Market Cap")), num(t.get("Current Price")), num(t.get("Stock P/E")),
                         num(t.get("Industry PE")), num(t.get("Book Value")), num(t.get("Price to book value")),
                         num(t.get("ROE")), num(t.get("ROCE")), num(t.get("ROIC")), num(t.get("Debt")),
                         num(t.get("Promoter holding")), doc["url"]))
            stats["stored"] += 1
            if stats["stored"] % 50 == 0:
                conn.commit()
                print(stats, flush=True)
        conn.commit()
    print("done", stats, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
