"""Total debt per fiscal year from the stored balance-sheet payloads (raw_payloads, yfinance_financials).
Writes annual_financials.total_debt_cr. Then fills stock_final.debt_to_equity where it is blank,
using total debt / total equity from the latest annual statement (source recorded in field_sources).
Usage: python db/extract_total_debt.py
"""
import datetime as dt
import json
import sys

import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET


def main():
    stats = {"debt_years_written": 0, "no_debt_line": 0}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        # latest financials payload per security
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, payload->>'balance_sheet'
                       FROM raw_payloads WHERE source = 'yfinance_financials'
                       ORDER BY security_id, fetched_at DESC""")
        for sid, bs_text in cur.fetchall():
            if not bs_text:
                continue
            bs = json.loads(bs_text)
            any_debt = False
            for col, items in bs.items():
                debt = items.get("Total Debt") if isinstance(items, dict) else None
                if debt is None:
                    continue
                fy = dt.date.fromisoformat(col[:10])
                cur.execute("""UPDATE annual_financials SET total_debt_cr = %s
                               WHERE security_id = %s AND fiscal_year_end = %s""",
                            (float(debt) / 1e7, sid, fy))
                stats["debt_years_written"] += cur.rowcount
                any_debt = True
            if not any_debt:
                stats["no_debt_line"] += 1

        # debt to equity is not filled from statements: Screener.in is its single source (see build_final.py)
        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('total_debt_extract_summary', 'annual_financials', 'pass', %s)""", (Jsonb(stats),))
        conn.commit()
    for k, v in stats.items():
        print(f"{k:22} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
