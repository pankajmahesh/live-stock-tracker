"""Load screener.in headline ratios for every stock from the logged-in Chrome session.

Opens each company page as a tab in the open Google Chrome window (profile you are signed into),
reads <ul id="top-ratios"> through AppleScript, stores the parsed values in screener_top_ratios,
and deletes the saved HTML once its row is committed. Chrome does not need to be closed.

Usage:
    ./venv/bin/python db/fetch_screener_top_chrome.py [--symbols A,B] [--sleep 3] [--html-dir DIR]
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
import time

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_screener_top_ratios import num, parse_top  # noqa: E402

from dbconfig import TARGET
JS = ("(function(){var e=document.querySelector('ul#top-ratios');if(!e)return 'NO_TOP_RATIOS:'+location.href;"
      "var n=e.querySelector('.number');if(!n||!n.textContent.trim())return 'PENDING';return e.outerHTML})()")
MARKER = "(logged-in profile)"
MIN_VALUES = 5  # a real page has at least market cap, price, P/E, ROE and ROCE


def read_block(sym):
    url = f"https://www.screener.in/company/{sym}/consolidated/"
    script = f'''
tell application "Google Chrome"
  activate
  tell front window
    set t to make new tab with properties {{URL:"{url}"}}
  end tell
  repeat 60 times
    delay 0.5
    if (loading of t) is false then exit repeat
  end repeat
  delay 12
  set out to "PENDING"
  repeat 60 times
    delay 1
    set out to execute t javascript "{JS}"
    if out does not start with "PENDING" then exit repeat
  end repeat
  close t
  return out
end tell'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout


def de_label(top):
    """Screener's headline debt to equity; the label is matched without regard to case."""
    for k, v in top.items():
        if k.strip().lower() == "debt to equity":
            return v
    return None


def filled(top):
    return sum(1 for v in top.values() if v and v.strip())


def read_filled(sym, sleep):
    """Read the block; if its values have not rendered yet, wait and read once more."""
    html = read_block(sym)
    if html.startswith("NO_TOP_RATIOS"):
        return html, None
    top = parse_top(html)
    if top and filled(top) < MIN_VALUES:
        time.sleep(sleep * 2)
        html = read_block(sym)
        top = parse_top(html) if not html.startswith("NO_TOP_RATIOS") else None
    return html, top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="")
    ap.add_argument("--sleep", type=float, default=3.0)
    ap.add_argument("--html-dir", required=True)
    ap.add_argument("--fill-debt-to-equity", action="store_true",
                    help="fill only Screener debt to equity for today's rows that do not have it yet")
    ap.add_argument("--retry-blank", action="store_true",
                    help="re-read today's logged-in rows that have any blank field; keeps stored values")
    ap.add_argument("--shard", default="0/1", help="worker index and count, e.g. 0/2 and 1/2 run in parallel")
    args = ap.parse_args()
    shard_idx, shard_n = (int(x) for x in args.shard.split("/"))
    os.makedirs(args.html_dir, exist_ok=True)
    today = dt.date.today()
    stats = {"stored": 0, "skipped_today": 0, "no_block": 0, "error": 0, "blank": 0}
    blank_list = []
    streak = 0

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        if args.symbols:
            cur.execute("SELECT id, symbol FROM securities WHERE symbol = ANY(%s) ORDER BY symbol",
                        ([x.strip().upper() for x in args.symbols.split(",") if x.strip()],))
        else:
            cur.execute("SELECT id, symbol FROM securities ORDER BY symbol")
        todo = cur.fetchall()
        if args.fill_debt_to_equity:
            cur.execute("""SELECT security_id FROM screener_top_ratios
                           WHERE as_of_date = %s AND debt_to_equity IS NULL""", (today,))
            wanted = {r[0] for r in cur.fetchall()}
            todo = [row for row in todo if row[0] in wanted]
            done = set()
        elif args.retry_blank:
            cur.execute("""SELECT t.security_id FROM screener_top_ratios t
                           WHERE t.as_of_date = %s AND t.url LIKE '%%logged-in profile)%%'
                             AND (t.market_cap_cr IS NULL OR t.current_price IS NULL OR t.stock_pe IS NULL
                                  OR t.industry_pe IS NULL OR t.book_value IS NULL OR t.price_to_book IS NULL
                                  OR t.roe_pct IS NULL OR t.roce_pct IS NULL OR t.roic_pct IS NULL
                                  OR t.debt_cr IS NULL OR t.promoter_pct IS NULL)""", (today,))
            wanted = {r[0] for r in cur.fetchall()}
            todo = [row for row in todo if row[0] in wanted]
            done = set()
        else:
            cur.execute("""SELECT security_id FROM screener_top_ratios
                           WHERE as_of_date = %s AND url LIKE %s""", (today, "%logged-in profile%"))
            done = {r[0] for r in cur.fetchall()}

        for i, (sid, sym) in enumerate(todo, 1):
            if (i - 1) % shard_n != shard_idx:
                continue
            if sid in done:
                stats["skipped_today"] += 1
                continue
            try:
                html, top = read_filled(sym, args.sleep)
            except Exception as e:  # Chrome not responding, tab failed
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
                print(f"{sym} no block: {html[:120]}", flush=True)
                if streak >= 5:
                    print("STOP: 5 pages without the ratios block (check login)", flush=True)
                    break
                time.sleep(args.sleep)
                continue

            path = os.path.join(args.html_dir, f"{sym}.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            if not top:
                stats["no_block"] += 1
                streak += 1
                os.remove(path)
                time.sleep(args.sleep)
                continue
            if filled(top) < MIN_VALUES:
                # values never rendered: do not store a blank row, keep the stock for a later run
                stats["blank"] += 1
                blank_list.append(sym)
                print(f"{sym} blank after retry, not stored", flush=True)
                os.remove(path)
                time.sleep(args.sleep)
                continue
            streak = 0

            if args.fill_debt_to_equity:
                cur.execute("UPDATE screener_top_ratios SET debt_to_equity = %s WHERE security_id = %s AND as_of_date = %s",
                            (num(de_label(top)), sid, today))
                conn.commit()
                os.remove(path)
                stats["stored"] += 1
                time.sleep(args.sleep)
                continue
            cur.execute("""INSERT INTO screener_top_ratios (security_id, as_of_date, market_cap_cr, current_price, stock_pe,
                               industry_pe, book_value, price_to_book, roe_pct, roce_pct, roic_pct, debt_cr, promoter_pct, url, debt_to_equity, peg_ratio)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (security_id, as_of_date) DO UPDATE SET market_cap_cr=COALESCE(EXCLUDED.market_cap_cr, screener_top_ratios.market_cap_cr),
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
                               peg_ratio=COALESCE(EXCLUDED.peg_ratio, screener_top_ratios.peg_ratio),
                               url=EXCLUDED.url, fetched_at=now()""",
                        (sid, today, num(top.get("Market Cap")), num(top.get("Current Price")), num(top.get("Stock P/E")),
                         num(top.get("Industry PE")), num(top.get("Book Value")), num(top.get("Price to book value")),
                         num(top.get("ROE")), num(top.get("ROCE")), num(top.get("ROIC")), num(top.get("Debt")),
                         num(top.get("Promoter holding")),
                         f"https://www.screener.in/company/{sym}/consolidated/ {MARKER}", num(de_label(top)),
                         num(top.get("PEG Ratio"))))
            conn.commit()
            os.remove(path)  # data is in the database; the HTML is no longer needed
            stats["stored"] += 1
            if i % 25 == 0:
                print(f"{i}/{len(todo)} {stats}", flush=True)
            time.sleep(args.sleep)

    if blank_list:
        print("blank (rerun later):", ",".join(blank_list), flush=True)
    print("done", stats, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
