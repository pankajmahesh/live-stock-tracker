"""Backfill screener_top_ratios.peg_ratio from the stored Screener pages (screener_pages.page_html).

Usage: ./venv/bin/python db/backfill_peg_ratio.py
Only fills rows where peg_ratio is still NULL. Safe to re-run.
"""
import os
import sys

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_screener_top_ratios import num, parse_top  # noqa: E402

from dbconfig import TARGET


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT p.security_id, p.as_of_date, p.page_html
                       FROM screener_pages p
                       JOIN screener_top_ratios t ON t.security_id = p.security_id AND t.as_of_date = p.as_of_date
                       WHERE t.peg_ratio IS NULL""")
        rows = cur.fetchall()
        filled = missing = 0
        for sid, day, html in rows:
            peg = num(parse_top(html).get("PEG Ratio"))
            if peg is None:
                missing += 1
                continue
            cur.execute("UPDATE screener_top_ratios SET peg_ratio = %s WHERE security_id = %s AND as_of_date = %s",
                        (peg, sid, day))
            filled += 1
        conn.commit()
    print(f"checked {len(rows)} rows: filled {filled}, no PEG on page {missing}", flush=True)


if __name__ == "__main__":
    main()
