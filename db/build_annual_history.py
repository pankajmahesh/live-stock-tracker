"""Load multi-year annual history (sales, net profit, equity capital, reserves, EPS) from the
Screener JSON extracts into annual_history_screener. Source: data/screener_json (from stored pages).

Values are in Rs crore, as Screener shows them. Column headers look like 'Mar 2018'. Each row keeps
the source date, so later analysis can be point in time.

Usage: ./venv/bin/python db/build_annual_history.py
"""
import datetime as dt
import json
import re
from pathlib import Path

import psycopg

from dbconfig import TARGET
JSON_DIR = Path(__file__).resolve().parent.parent / "data" / "screener_json"
MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8,
          "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}


def num(text):
    if text is None:
        return None
    s = str(text).replace(",", "").replace("%", "").replace("₹", "").strip()
    s = re.sub(r"[^\d.\-]", "", s)
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def parse_header(header):
    """'Mar 2018' -> (month, year). Returns None for anything else (e.g. TTM)."""
    m = re.match(r"([A-Za-z]{3}) (\d{4})", header.strip())
    if not m or m.group(1) not in MONTHS:
        return None
    return MONTHS[m.group(1)], int(m.group(2))


def fy_end(header, fy_month):
    """Fiscal year end for a header, only if it falls in this company's own year-end month."""
    parsed = parse_header(header)
    if parsed is None or parsed[0] != fy_month:
        return None
    month, year = parsed
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return nxt - dt.timedelta(days=1)


def company_fy_month(headers):
    """A company's annual columns share one month (March for most, December or June for some)."""
    months = [parse_header(h)[0] for h in headers if parse_header(h)]
    return max(set(months), key=months.count) if months else None


def row_by_label(table, label):
    """Screener labels carry a trailing '+' or '-' marker, so match on the stem."""
    for k, v in table.get("rows", {}).items():
        if k.strip().rstrip("+-").strip() == label:
            return v
    return None


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT symbol, id FROM securities")
        sid_by_symbol = {s: i for s, i in cur.fetchall()}

    rows = []
    skipped = 0
    for path in sorted(JSON_DIR.glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        sid = sid_by_symbol.get(d.get("symbol"))
        if sid is None:
            skipped += 1
            continue
        as_of = dt.date.fromisoformat(d["as_of_date"])
        fv = num(d.get("headline", {}).get("Face Value"))
        pl = d["sections"].get("profit-loss") or {}
        bs = d["sections"].get("balance-sheet") or {}
        sales = row_by_label(pl, "Sales")
        profit = row_by_label(pl, "Net Profit")
        eps = row_by_label(pl, "EPS in Rs")
        eq_cap = row_by_label(bs, "Equity Capital")
        reserves = row_by_label(bs, "Reserves")
        cf = d["sections"].get("cash-flow") or {}
        ra = d["sections"].get("ratios") or {}
        extra = {
            "op": row_by_label(pl, "Operating Profit"), "opm": row_by_label(pl, "OPM %"),
            "int": row_by_label(pl, "Interest"), "dep": row_by_label(pl, "Depreciation"),
            "pbt": row_by_label(pl, "Profit before tax"), "bor": row_by_label(bs, "Borrowings"),
            "ta": row_by_label(bs, "Total Assets"), "cfo": row_by_label(cf, "Cash from Operating Activity"),
            "fcf": row_by_label(cf, "Free Cash Flow"), "roce": row_by_label(ra, "ROCE %"),
            "debtor": row_by_label(ra, "Debtor Days"), "ccc": row_by_label(ra, "Cash Conversion Cycle"),
        }
        fy_month = company_fy_month(pl.get("headers") or [])
        headers = set((pl.get("headers") or []) + (bs.get("headers") or []))
        for h in headers:
            fye = fy_end(h, fy_month)
            if fye is None or fye > as_of:
                continue
            ex = {k: (num(v.get(h)) if v else None) for k, v in extra.items()}
            rows.append((sid, fye,
                         num(sales.get(h)) if sales else None,
                         num(profit.get(h)) if profit else None,
                         num(eq_cap.get(h)) if eq_cap else None,
                         num(reserves.get(h)) if reserves else None,
                         num(eps.get(h)) if eps else None,
                         fv, as_of,
                         ex["op"], ex["opm"], ex["int"], ex["dep"], ex["pbt"], ex["bor"], ex["ta"],
                         ex["cfo"], ex["fcf"], ex["roce"], ex["debtor"], ex["ccc"]))

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO annual_history_screener (security_id, fiscal_year_end, sales_cr, net_profit_cr,
                equity_capital_cr, reserves_cr, eps, face_value, source_as_of,
                operating_profit_cr, opm_pct, interest_cr, depreciation_cr, pbt_cr, borrowings_cr,
                total_assets_cr, cfo_cr, fcf_cr, roce_pct, debtor_days, ccc_days)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (security_id, fiscal_year_end) DO UPDATE SET
                sales_cr = EXCLUDED.sales_cr, net_profit_cr = EXCLUDED.net_profit_cr,
                equity_capital_cr = EXCLUDED.equity_capital_cr, reserves_cr = EXCLUDED.reserves_cr,
                eps = EXCLUDED.eps, face_value = EXCLUDED.face_value, source_as_of = EXCLUDED.source_as_of,
                operating_profit_cr = EXCLUDED.operating_profit_cr, opm_pct = EXCLUDED.opm_pct,
                interest_cr = EXCLUDED.interest_cr, depreciation_cr = EXCLUDED.depreciation_cr,
                pbt_cr = EXCLUDED.pbt_cr, borrowings_cr = EXCLUDED.borrowings_cr,
                total_assets_cr = EXCLUDED.total_assets_cr, cfo_cr = EXCLUDED.cfo_cr, fcf_cr = EXCLUDED.fcf_cr,
                roce_pct = EXCLUDED.roce_pct, debtor_days = EXCLUDED.debtor_days, ccc_days = EXCLUDED.ccc_days
        """, rows)
        conn.commit()
        cur.execute("SELECT COUNT(*), COUNT(DISTINCT security_id), MIN(fiscal_year_end), MAX(fiscal_year_end) "
                    "FROM annual_history_screener")
        n, ns, lo, hi = cur.fetchone()
    print(f"loaded {len(rows)} rows; table has {n} rows, {ns} securities, {lo} to {hi}; skipped {skipped}")


if __name__ == "__main__":
    main()
