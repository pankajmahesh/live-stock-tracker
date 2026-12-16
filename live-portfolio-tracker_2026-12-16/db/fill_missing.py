"""Fill blank values in stock_final from sources that already exist. Never overwrites a value that is present.

Fill order per field (first source with a value wins):
    day_change_pct   latest yfinance quote
    market_cap_cr    latest yfinance snapshot, then screen tab (tab 130 before tab 500)
    pe_ratio         screen tab P/E (tab 130 before tab 500)
    eps_inr          screen tab EPS 12M (tab 130 before tab 500)
    ROE and ROCE are NOT filled from statements: Screener.in is the single source (blanks stay blank)
Each filled field is recorded in field_sources with its source and filled_missing = true.
Usage: python db/fill_missing.py
"""
import sys
import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET

FILLS = {
    "day_change_pct": ("""SELECT DISTINCT ON (security_id) security_id, day_change_pct FROM price_quotes
                          WHERE source = 'yfinance' AND day_change_pct IS NOT NULL ORDER BY security_id, quoted_at DESC""",
                       "yfinance_quote"),
    "market_cap_cr": ("""SELECT DISTINCT ON (security_id) security_id, market_cap_cr FROM fundamental_source_snapshots
                         WHERE source = 'yfinance' AND market_cap_cr IS NOT NULL ORDER BY security_id, as_of_date DESC""",
                      "yfinance_snapshot"),
    "pe_ratio": ("""SELECT DISTINCT ON (security_id) security_id, pe FROM screener_metrics
                    WHERE pe IS NOT NULL ORDER BY security_id, CASE source_tab WHEN 'tab130' THEN 0 ELSE 1 END""",
                 "screen_tab"),
    "eps_inr": ("""SELECT DISTINCT ON (security_id) security_id, eps_12m_inr FROM screener_metrics
                   WHERE eps_12m_inr IS NOT NULL ORDER BY security_id, CASE source_tab WHEN 'tab130' THEN 0 ELSE 1 END""",
                "screen_tab"),
}


def main():
    filled = {}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        for field, spec in FILLS.items():
            if spec is None:
                continue
            sql, source = spec
            cur.execute(sql)
            values = {sid: v for sid, v in cur.fetchall()}
            cur.execute(f"SELECT security_id FROM stock_final WHERE {field} IS NULL")
            targets = [r[0] for r in cur.fetchall()]
            n = 0
            for sid in targets:
                if sid not in values:
                    continue
                cur.execute(f"""UPDATE stock_final SET {field} = %s,
                                    field_sources = jsonb_set(field_sources, %s, %s, true)
                                WHERE security_id = %s AND {field} IS NULL""",
                            (values[sid], [field], Jsonb({"source": source, "filled_missing": True}), sid))
                n += cur.rowcount
            filled[field] = n
        # manual inputs: only where the stock_final field is still blank after the sources above
        for field in ("roe", "market_cap_cr"):
            cur.execute("""SELECT DISTINCT ON (security_id) security_id, value, source, as_of_text
                           FROM manual_inputs WHERE field_name = %s ORDER BY security_id, entered_at DESC""", (field,))
            n = 0
            for sid, value, src, as_of in cur.fetchall():
                cur.execute(f"""UPDATE stock_final SET {field} = %s,
                                    field_sources = jsonb_set(field_sources, %s, %s, true)
                                WHERE security_id = %s AND {field} IS NULL""",
                            (value, [field], Jsonb({"source": "manual_input", "name": src, "as_of": as_of,
                                                    "filled_missing": True}), sid))
                n += cur.rowcount
            filled[f"{field}_manual"] = n
        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('fill_missing_summary', 'stock_final', 'pass', %s)""", (Jsonb(filled),))
        conn.commit()
    for k, v in filled.items():
        print(f"{k:16} filled {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
