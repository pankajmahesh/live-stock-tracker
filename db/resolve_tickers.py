"""Resolve each screener stock to its NSE ticker and official name.

For every stock in screener_metrics:
  1. try <code>.NS from the screener link; accept if the official name agrees with the sheet name
  2. otherwise search the sheet name on yfinance and take an NSE ('NSI') listing whose name agrees
  3. otherwise record 'ticker_unresolved' (no NSE listing found; not changed)

Accepted matches update securities.symbol, yahoo_ticker and company_name. Symbol changes are safe
because every other table references securities by id. Nothing is changed for unresolved stocks.
Usage: python db/resolve_tickers.py [--target ...]
"""
import argparse
import re
import sys

import psycopg
import yfinance as yf
from psycopg.types.json import Jsonb

from dbconfig import TARGET
SUFFIX = {"limited", "ltd", "company", "co", "india", "the", "corporation", "corp", "private", "pvt", "inds", "ind"}


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(w for w in s.split() if w not in SUFFIX)


def agrees(sheet_name, official):
    # Spaces are ignored, so 'A B B' agrees with 'ABB India Limited'
    a, b = norm(sheet_name).replace(" ", ""), norm(official).replace(" ", "")
    if not a or not b:
        return False
    return b.startswith(a) or a in b


def try_code(code, sheet_name):
    try:
        info = yf.Ticker(f"{code}.NS").info or {}
    except Exception:
        return None
    official = info.get("longName") or info.get("shortName")
    if official and agrees(sheet_name, official):
        return code, official
    return None


def try_search(sheet_name):
    try:
        quotes = yf.Search(sheet_name, max_results=8).quotes
    except Exception:
        return None
    for q in quotes:
        sym = q.get("symbol", "")
        if q.get("exchange") == "NSI" and sym.endswith(".NS"):
            official = q.get("longname") or q.get("shortname") or ""
            if agrees(sheet_name, official):
                return sym[:-3], official
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=TARGET)
    args = ap.parse_args()
    stats = {"checked": 0, "already_ok": 0, "resolved": 0, "unresolved": 0}

    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.id, s.symbol, sm.sheet_company_name, s.company_name
                       FROM securities s JOIN screener_metrics sm ON sm.security_id = s.id
                       ORDER BY s.symbol""")
        rows = cur.fetchall()
        for sid, symbol, sheet_name, official in rows:
            stats["checked"] += 1
            if official and agrees(sheet_name, official) and not symbol.isdigit():
                stats["already_ok"] += 1
                continue
            hit = try_code(symbol, sheet_name) if not symbol.isdigit() else None
            if hit is None:
                hit = try_search(sheet_name)
            if hit is None:
                stats["unresolved"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('ticker_unresolved', 'securities', %s, 'warn', %s)""",
                            (sid, Jsonb({"symbol": symbol, "sheet_company": sheet_name})))
                continue
            new_symbol, official_name = hit
            cur.execute("SELECT id FROM securities WHERE symbol = %s AND id <> %s", (new_symbol, sid))
            if cur.fetchone():
                stats["unresolved"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('ticker_conflict', 'securities', %s, 'warn', %s)""",
                            (sid, Jsonb({"symbol": symbol, "resolved_to": new_symbol})))
                continue
            cur.execute("""UPDATE securities SET symbol = %s, yahoo_ticker = %s, company_name = %s WHERE id = %s""",
                        (new_symbol, f"{new_symbol}.NS", official_name, sid))
            cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                           VALUES ('ticker_resolved', 'securities', %s, 'pass', %s)""",
                        (sid, Jsonb({"from": symbol, "to": new_symbol, "official": official_name})))
            stats["resolved"] += 1
            conn.commit()
        conn.commit()
    for k, v in stats.items():
        print(f"{k:12} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
