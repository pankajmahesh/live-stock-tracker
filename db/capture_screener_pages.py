"""Capture the whole logged-in screener.in company page for each stock into PostgreSQL.

Each page is stored once per day in screener_pages (page_html), and its headline ratios are
parsed into screener_top_ratios (including debt to equity). After capture, nothing needs Chrome.
Uses the Chrome window you are signed into: opens one tab per stock and closes only that tab.
Chrome itself is never quit.

Usage:
    ./venv/bin/python db/capture_screener_pages.py [--symbols A,B] [--sleep 3] [--shard 0/3]
"""
import argparse
import datetime as dt
import os
import platform
import subprocess
import sys
import time

import psycopg
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_screener_top_ratios import num, parse_top  # noqa: E402
from fetch_screener_top_chrome import de_label, filled, MIN_VALUES  # noqa: E402

from dbconfig import TARGET
JS = ("(function(){var e=document.querySelector('ul#top-ratios');if(!e)return 'NO_TOP_RATIOS:'+location.href;"
      "var n=e.querySelector('.number');if(!n||!n.textContent.trim())return 'PENDING';"
      "return document.documentElement.outerHTML})()")


CONSOLIDATED_SUFFIX = ""
PROFILE = "Default"  # pankaj.mahesh@gmail.com; pages must never open in another profile


def read_page(sym, suffix=""):
    # EC2 has no macOS Chrome/AppleScript session.  Screener's public company
    # page exposes the headline ratio block, so use a polite HTTP fetch there.
    # Set SCREENER_CAPTURE_MODE=chrome to retain the signed-in local workflow.
    mode = os.environ.get("SCREENER_CAPTURE_MODE", "http" if platform.system() != "Darwin" else "chrome").lower()
    # Opens in Chrome's front window (the one signed in as pankaj.mahesh@gmail.com).
    # The page must show a logged-in session (logout link), which is checked before storing.
    url = f"https://www.screener.in/company/{sym}/{suffix}"
    if mode == "http":
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; LiveStockTracker/1.0)"}, timeout=30)
        response.raise_for_status()
        return response.text
    script = f'''
tell application "Google Chrome"
  tell front window
    set t to make new tab with properties {{URL:"{url}"}}
  end tell
  repeat 60 times
    delay 0.5
    if (loading of t) is false then exit repeat
  end repeat
  delay 6
  set out to "PENDING"
  repeat 60 times
    delay 1
    set out to execute t javascript "{JS}"
    if out does not start with "PENDING" then exit repeat
  end repeat
  close t
  return out
end tell'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=240)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    html_out = r.stdout
    if html_out.lstrip().startswith("<") and "logout" not in html_out.lower():
        raise RuntimeError("page is not logged in; not stored")
    return html_out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="")
    ap.add_argument("--sleep", type=float, default=3.0)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--pause-every", type=int, default=0, help="pause after this many page opens")
    ap.add_argument("--pause-seconds", type=int, default=600)
    ap.add_argument("--force", action="store_true", help="re-capture stocks already captured today")
    ap.add_argument("--date", default="", help="as_of_date to store, YYYY-MM-DD (default: today)")
    ap.add_argument("--consolidated", action="store_true", help="capture the consolidated page (/consolidated/)")
    args = ap.parse_args()
    global CONSOLIDATED_SUFFIX
    CONSOLIDATED_SUFFIX = "consolidated/" if args.consolidated else ""
    shard_idx, shard_n = (int(x) for x in args.shard.split("/"))
    today = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    stats = {"stored": 0, "skipped_today": 0, "no_block": 0, "blank": 0, "error": 0}
    streak = 0
    opens = 0

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        if args.symbols:
            cur.execute("SELECT id, symbol FROM securities WHERE symbol = ANY(%s) ORDER BY symbol",
                        ([x.strip().upper() for x in args.symbols.split(",") if x.strip()],))
        else:
            cur.execute("SELECT id, symbol FROM securities ORDER BY symbol")
        todo = cur.fetchall()
        cur.execute("SELECT security_id FROM screener_pages WHERE as_of_date = %s", (today,))
        done = {r[0] for r in cur.fetchall()}

        for i, (sid, sym) in enumerate(todo, 1):
            if (i - 1) % shard_n != shard_idx:
                continue
            if sid in done and not args.force:
                stats["skipped_today"] += 1
                continue
            opens += 1
            if args.pause_every and opens % args.pause_every == 0:
                print(f"paused {args.pause_seconds}s after {opens} page opens", flush=True)
                time.sleep(args.pause_seconds)
            try:
                html = read_page(sym, CONSOLIDATED_SUFFIX)
            except Exception as e:
                stats["error"] += 1
                streak += 1
                print(f"{sym} error: {e}", flush=True)
                if streak >= 5:
                    print("STOP: 5 errors in a row", flush=True)
                    break
                time.sleep(args.sleep)
                continue
            if html.startswith("NO_TOP_RATIOS"):
                stats["no_block"] += 1
                streak += 1
                print(f"{sym} no block", flush=True)
                if streak >= 5:
                    print("STOP: 5 pages without the ratios block (check login)", flush=True)
                    break
                time.sleep(args.sleep)
                continue
            top = parse_top(html)
            if not top or filled(top) < MIN_VALUES:
                stats["blank"] += 1
                print(f"{sym} blank after wait, not stored", flush=True)
                time.sleep(args.sleep)
                continue
            streak = 0
            url = f"https://www.screener.in/company/{sym}/ (logged-in profile)"
            cur.execute("""INSERT INTO screener_pages (security_id, as_of_date, url, page_html)
                           VALUES (%s, %s, %s, %s)
                           ON CONFLICT (security_id, as_of_date) DO UPDATE SET page_html = EXCLUDED.page_html,
                               url = EXCLUDED.url, fetched_at = now()""", (sid, today, url, html))
            cur.execute("""INSERT INTO screener_top_ratios (security_id, as_of_date, market_cap_cr, current_price, stock_pe,
                               industry_pe, book_value, price_to_book, roe_pct, roce_pct, roic_pct, debt_cr, promoter_pct,
                               debt_to_equity, url, peg_ratio)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (security_id, as_of_date) DO UPDATE SET
                               market_cap_cr=COALESCE(EXCLUDED.market_cap_cr, screener_top_ratios.market_cap_cr),
                               current_price=COALESCE(EXCLUDED.current_price, screener_top_ratios.current_price),
                               stock_pe=COALESCE(EXCLUDED.stock_pe, screener_top_ratios.stock_pe),
                               industry_pe=COALESCE(EXCLUDED.industry_pe, screener_top_ratios.industry_pe),
                               book_value=COALESCE(EXCLUDED.book_value, screener_top_ratios.book_value),
                               price_to_book=COALESCE(EXCLUDED.price_to_book, screener_top_ratios.price_to_book),
                               roe_pct=COALESCE(EXCLUDED.roe_pct, screener_top_ratios.roe_pct),
                               roce_pct=COALESCE(EXCLUDED.roce_pct, screener_top_ratios.roce_pct),
                               roic_pct=COALESCE(EXCLUDED.roic_pct, screener_top_ratios.roic_pct),
                               debt_cr=COALESCE(EXCLUDED.debt_cr, screener_top_ratios.debt_cr),
                               promoter_pct=COALESCE(EXCLUDED.promoter_pct, screener_top_ratios.promoter_pct),
                               debt_to_equity=COALESCE(EXCLUDED.debt_to_equity, screener_top_ratios.debt_to_equity),
                               peg_ratio=COALESCE(EXCLUDED.peg_ratio, screener_top_ratios.peg_ratio),
                               url=EXCLUDED.url, fetched_at=now()""",
                        (sid, today, num(top.get("Market Cap")), num(top.get("Current Price")), num(top.get("Stock P/E")),
                         num(top.get("Industry PE")), num(top.get("Book Value")),
                         (num(top.get("Current Price")) / num(top.get("Book Value"))
                          if num(top.get("Current Price")) is not None and num(top.get("Book Value")) not in (None, 0)
                          else num(top.get("Price to book value"))),
                         num(top.get("ROE")), num(top.get("ROCE")), num(top.get("ROIC")), num(top.get("Debt")),
                         num(top.get("Promoter holding")), num(de_label(top)), url, num(top.get("PEG Ratio"))))
            conn.commit()
            stats["stored"] += 1
            if i % 25 == 0:
                print(f"{i}/{len(todo)} {stats}", flush=True)
            time.sleep(args.sleep)

    print("done", stats, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
