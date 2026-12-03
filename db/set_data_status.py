"""Set stock_final.data_status and missing_fields.

complete    every core field the model uses is present
incomplete  at least one core field is blank (listed in missing_fields)

Core fields: market_cap_cr, pe_ratio, eps_inr, roe, fcf_cr, debt_to_equity
plus roce for corporate stocks (banks, NBFCs, housing finance and insurers do not need ROCE).
Writes status only; no data values change.

Usage: python db/set_data_status.py
"""
import sys

import psycopg

from dbconfig import TARGET
CORE = ["market_cap_cr", "pe_ratio", "eps_inr", "roe", "fcf_cr", "debt_to_equity"]
CORPORATE_ONLY = ["roce"]


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT security_id, segment, market_cap_cr, pe_ratio, eps_inr, roe, roce, fcf_cr, debt_to_equity "
                    "FROM stock_final")
        cols = ["security_id", "segment"] + CORE + CORPORATE_ONLY
        counts = {"complete": 0, "incomplete": 0}
        for r in cur.fetchall():
            row = dict(zip(cols, r))
            needed = CORE + (CORPORATE_ONLY if row["segment"] != "bank_nbfc" else [])
            missing = [f for f in needed if row[f] is None]
            status = "incomplete" if missing else "complete"
            counts[status] += 1
            cur.execute("UPDATE stock_final SET data_status = %s, missing_fields = %s WHERE security_id = %s",
                        (status, missing, row["security_id"]))
        conn.commit()
    print(counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
