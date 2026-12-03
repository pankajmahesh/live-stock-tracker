"""Import a screen tab (Google Sheet) into screener_metrics.

Tabs
    tab500  company cells link to screener.in/company/<CODE>/ ; <CODE> is the NSE symbol
    tab130  header 'NSE ticker' holds the NSE symbol

Rules (both tabs)
    * only NSE tickers are imported. BSE numeric codes and entries that are not tickers
      ('NO MATCH', '(PART OF SBIN)') are skipped and recorded ('screen_not_nse')
    * a code in securities is matched exactly. A code not in securities is added only if its
      market cap is at least 500 Cr (--add-missing), otherwise skipped
    * a sheet name that does not agree with the official name is recorded ('screen_name_mismatch')
      but the row is still written, because the code decides the match

Usage: python db/import_screen_tab.py --tab tab500|tab130 [--file x.xlsx] [--add-missing]
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import re
import sys
import urllib.request

import openpyxl
import psycopg
from psycopg.types.json import Jsonb

from dbconfig import TARGET

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "assets"))
from excluded_symbols import EXCLUDED_SYMBOLS  # noqa: E402
GID = {"tab500": "1985147388", "tab130": "1011017957"}
SHEET = "https://docs.google.com/spreadsheets/d/1dG8k__Px2cLokiJ3wDH2WzGHQuH2bmqDbsWI49TN228"
CODE_RE = re.compile(r"screener\.in/company/([^/?#]+)/?", re.I)
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9&\-]*$")
SUFFIX = {"limited", "ltd", "company", "co", "india", "the", "corporation", "corp", "private", "pvt"}


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(w for w in s.split() if w not in SUFFIX)


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s in ("", "-", "NA", "#N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def positive(v):
    x = num(v)
    return x if x is not None and x > 0 else None


def read_rows(tab, path=None):
    data = open(path, "rb").read() if path else urllib.request.urlopen(
        f"{SHEET}/export?format=xlsx&gid={GID[tab]}", timeout=120).read()
    ws = openpyxl.load_workbook(io.BytesIO(data)).active
    # header row: the row that has 'Company'
    hrow = next(r for r in range(1, 10) if "Company" in [ws.cell(r, c).value for c in range(1, ws.max_column + 1)])
    header = [ws.cell(hrow, c).value for c in range(1, ws.max_column + 1)]
    out = []
    for r in range(hrow + 1, ws.max_row + 1):
        values = {header[c - 1]: ws.cell(r, c).value for c in range(1, ws.max_column + 1) if header[c - 1]}
        if not values.get("Company"):
            continue
        name_cell = ws.cell(r, header.index("Company") + 1)
        if tab == "tab500":
            link = name_cell.hyperlink.target if name_cell.hyperlink else ""
            m = CODE_RE.search(link or "")
            values["_code"] = m.group(1).upper() if m else None
        else:
            values["_code"] = str(values.get("NSE ticker") or "").strip().upper() or None
        out.append(values)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tab", required=True, choices=["tab500", "tab130"])
    ap.add_argument("--target", default=TARGET)
    ap.add_argument("--file", default=None)
    ap.add_argument("--add-missing", action="store_true")
    args = ap.parse_args()

    rows = read_rows(args.tab, args.file)
    today = dt.date.today()
    now = dt.datetime.now(dt.timezone.utc)
    stats = {"rows": len(rows), "written": 0, "not_nse": 0, "unmatched": 0, "below_500cr": 0,
             "added_securities": 0, "name_mismatch": 0, "rejected": 0}

    with psycopg.connect(args.target) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol, company_name FROM securities")
        by_symbol = {sym: (sid, name) for sid, sym, name in cur.fetchall()}

        cur.execute("INSERT INTO ingest_runs (source, status) VALUES (%s, 'running') RETURNING id", (args.tab,))
        run_id = cur.fetchone()[0]

        for r in rows:
            name = str(r.get("Company") or "").strip()
            code = r["_code"]
            if not code or code.isdigit() or not TICKER_RE.match(code):
                stats["not_nse"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                               VALUES ('screen_not_nse', 'screener_metrics', 'warn', %s)""",
                            (Jsonb({"tab": args.tab, "sheet_company": name, "code": code}),))
                continue
            if code in EXCLUDED_SYMBOLS:  # on the ignore list: never written, same as the price import
                stats["excluded"] = stats.get("excluded", 0) + 1
                continue
            if code not in by_symbol:
                mcap = positive(r.get("Mar Cap Rs.Cr."))
                if not args.add_missing or mcap is None or mcap < 500:
                    key = "below_500cr" if mcap is not None and mcap < 500 else "unmatched"
                    stats[key] += 1
                    cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                                   VALUES ('screen_unmatched', 'screener_metrics', 'warn', %s)""",
                                (Jsonb({"tab": args.tab, "sheet_company": name, "code": code, "mcap_cr": mcap}),))
                    continue
                cur.execute("""INSERT INTO securities (symbol, company_name, validation_status, validated_at)
                               VALUES (%s, %s, 'accepted', %s) ON CONFLICT (symbol) DO NOTHING RETURNING id""",
                            (code, name, now))
                row = cur.fetchone()
                if row:
                    by_symbol[code] = (row[0], name)
                    stats["added_securities"] += 1
                else:
                    cur.execute("SELECT id FROM securities WHERE symbol = %s", (code,))
                    by_symbol[code] = (cur.fetchone()[0], name)
            sid, official = by_symbol[code]
            if official and norm(name) and norm(name) not in norm(official) and not norm(official).startswith(norm(name)):
                stats["name_mismatch"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('screen_name_mismatch', 'screener_metrics', %s, 'warn', %s)""",
                            (sid, Jsonb({"tab": args.tab, "sheet_company": name, "official": official, "code": code})))

            payload = json.dumps({k: (str(v) if v is not None else None) for k, v in r.items()}, sort_keys=True)
            cur.execute("""INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                        (run_id, sid, args.tab, now, Jsonb(json.loads(payload)),
                         hashlib.sha256(payload.encode()).hexdigest()))
            raw_id = cur.fetchone()[0]
            try:
                with conn.transaction():
                    cur.execute("""INSERT INTO screener_metrics (security_id, as_of_date, source_tab, cmp_inr, market_cap_cr,
                                       industry_pe, pe, peg, roe_pct, roe_3y_pct, roce_pct, profit_growth_pct,
                                       profit_var_3y_pct, eps_12m_inr, eps_var_3y_pct, return_3y_pct,
                                       promoter_holding_pct, pledged_pct, dma50_inr, current_ratio, opm_pct,
                                       sheet_company_name, raw_payload_id)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (security_id, as_of_date, source_tab) DO UPDATE SET
                                       cmp_inr=EXCLUDED.cmp_inr, market_cap_cr=EXCLUDED.market_cap_cr,
                                       industry_pe=EXCLUDED.industry_pe, pe=EXCLUDED.pe, peg=EXCLUDED.peg,
                                       roe_pct=EXCLUDED.roe_pct, roe_3y_pct=EXCLUDED.roe_3y_pct, roce_pct=EXCLUDED.roce_pct,
                                       profit_growth_pct=EXCLUDED.profit_growth_pct, profit_var_3y_pct=EXCLUDED.profit_var_3y_pct,
                                       eps_12m_inr=EXCLUDED.eps_12m_inr, eps_var_3y_pct=EXCLUDED.eps_var_3y_pct,
                                       return_3y_pct=EXCLUDED.return_3y_pct, promoter_holding_pct=EXCLUDED.promoter_holding_pct,
                                       pledged_pct=EXCLUDED.pledged_pct, dma50_inr=EXCLUDED.dma50_inr,
                                       current_ratio=EXCLUDED.current_ratio, opm_pct=EXCLUDED.opm_pct,
                                       sheet_company_name=EXCLUDED.sheet_company_name, raw_payload_id=EXCLUDED.raw_payload_id,
                                       built_at=now()""",
                                (sid, today, args.tab, positive(r.get("CMP Rs.")), positive(r.get("Mar Cap Rs.Cr.")),
                                 num(r.get("Ind PE")), num(r.get("P/E")), num(r.get("PEG")), num(r.get("ROE %")),
                                 num(r.get("ROE 3Yr %")), num(r.get("ROCE %")), num(r.get("Profit growth %")),
                                 num(r.get("Profit Var 3Yrs %")), num(r.get("EPS 12M Rs.")), num(r.get("EPS Var 3Yrs %")),
                                 num(r.get("3Yrs return %")), num(r.get("Prom. Hold. %")), num(r.get("Pledged %")),
                                 num(r.get("50 DMA Rs.")), num(r.get("Current ratio")), num(r.get("OPM %")),
                                 name, raw_id))
                stats["written"] += 1
            except psycopg.errors.CheckViolation as e:
                stats["rejected"] += 1
                cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, security_id, status, detail)
                               VALUES ('screen_row_rejected', 'screener_metrics', %s, 'fail', %s)""",
                            (sid, Jsonb({"tab": args.tab, "sheet_company": name, "error": str(e).splitlines()[0][:200]})))

        cur.execute("""INSERT INTO data_quality_checks (check_name, entity_type, status, detail)
                       VALUES ('screen_import_summary', 'ingest_runs', 'pass', %s)""",
                    (Jsonb({**stats, "tab": args.tab, "run_id": run_id}),))
        cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s WHERE id=%s",
                    (stats["rows"], stats["written"], run_id))
        conn.commit()
    for k, v in stats.items():
        print(f"{k:16} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
