"""Append each stock's daily close to prices_daily from the last live quote before 15:30 IST.

Run after market close on weekdays. Only inserts stocks that have no close yet for the date,
so existing rows (Yahoo backfill or earlier closes) are never changed.
Usage: ./venv/bin/python db/append_daily_close.py [YYYY-MM-DD]   (default: today, IST)
"""
import datetime as dt
import sys

import psycopg

from dbconfig import TARGET


def main(day: dt.date):
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""
            WITH last_q AS (
              SELECT DISTINCT ON (q.security_id) q.security_id, q.price
              FROM price_quotes q
              WHERE (q.quoted_at AT TIME ZONE 'Asia/Kolkata')
                    BETWEEN (%(d)s::date + TIME '09:15') AND (%(d)s::date + TIME '15:30')
              ORDER BY q.security_id, q.quoted_at DESC)
            INSERT INTO prices_daily (security_id, trade_date, close_price, source)
            SELECT l.security_id, %(d)s, l.price, 'sheet_last_quote' FROM last_q l
            WHERE NOT EXISTS (SELECT 1 FROM prices_daily p WHERE p.security_id = l.security_id
                              AND p.trade_date = %(d)s)
            ON CONFLICT (security_id, trade_date) DO NOTHING""", {"d": day})
        inserted = cur.rowcount
        cur.execute("SELECT COUNT(*) FROM prices_daily WHERE trade_date = %s", (day,))
        total = cur.fetchone()[0]
        conn.commit()
    print(f"{day}: inserted {inserted}; stocks with a close for this day: {total}")


if __name__ == "__main__":
    day = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.datetime.now().date()
    main(day)
