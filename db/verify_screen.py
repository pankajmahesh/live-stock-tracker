"""Verify stocks in stock_final against the screening criteria.

Each criterion gives pass, fail, or unverified (the value is not stored). Nothing is filled with a default.
Criteria that need the last 3 years of statements, or pledge data, are reported as unverified until those are loaded.
"""
import csv
import os
import sys
import psycopg

from dbconfig import TARGET
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "screen", "verify_screen.csv")

# (criterion label, column, test, threshold, note)
CHECKS = [
    ("Market cap > 500 Cr", "market_cap_cr", ">", 500, ""),
    ("Debt to equity < 1", "debt_to_equity", "<", 1, ""),
    ("ROE > 15% (current year)", "roe", ">", 0.15, "3-year average not stored yet"),
    ("FCF > 1 Cr (current year)", "fcf_cr", ">", 1, "each of 3 years not stored yet"),
    ("Profit growth > 15% (1-year)", "earnings_growth", ">", 0.15, "3-year CAGR not stored yet"),
]
UNVERIFIED = ["Average ROE 3Y > 15%", "Profit growth 3Y CAGR > 15%", "FCF > 1 Cr each of 3 years", "Pledged % < 20%"]


def ok(value, op, threshold):
    return value > threshold if op == ">" else value < threshold


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cols = [c for _, c, *_ in CHECKS]
        cur.execute(f"SELECT symbol, company_name, {', '.join(cols)} FROM stock_final ORDER BY symbol")
        rows = cur.fetchall()

    summary = {label: {"pass": 0, "fail": 0, "unverified": 0} for label, *_ in CHECKS}
    fails = []
    for row in rows:
        symbol, name = row[0], row[1]
        values = row[2:]
        for (label, col, op, thr, note), v in zip(CHECKS, values):
            if v is None:
                summary[label]["unverified"] += 1
                continue
            v = float(v)
            if ok(v, op, thr):
                summary[label]["pass"] += 1
            else:
                summary[label]["fail"] += 1
                fails.append({"symbol": symbol, "company": name, "criterion": label,
                              "value": round(v, 4), "required": f"{op} {thr}"})

    print(f"stocks checked: {len(rows)}")
    print(f"{'criterion':34}{'pass':>7}{'fail':>7}{'no data':>9}")
    for label, *_ in CHECKS:
        s = summary[label]
        print(f"{label:34}{s['pass']:>7}{s['fail']:>7}{s['unverified']:>9}")
    print("\nNot verifiable yet:")
    for u in UNVERIFIED:
        print(f"  - {u}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["symbol", "company", "criterion", "value", "required"])
        w.writeheader()
        w.writerows(fails)
    print(f"\nmismatches: {len(fails)} rows -> {os.path.relpath(OUT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
