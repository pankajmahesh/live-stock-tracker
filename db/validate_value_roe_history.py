"""Long-history test of the frozen rule value_roe_v1 (rule as in db/forward_log.py; not changed here).

Inputs come from annual_history_screener (Screener pages, March year-ends, back to 2010).
Point-in-time at each month-end t:
    fundamentals  latest March year-end with fiscal_year_end + 90 days <= t (reporting lag)
    book value    equity capital + reserves (Rs crore)
    shares        equity capital (Rs crore) x 1e7 / face value  (face value is today's value; splits
                  before the test are not adjusted, so P/B is approximate for split stocks)
    price         close on or before t; forward return = close on or before t + 365 days
    ROE           net profit / (equity capital + reserves)
Rule:   P/B low + ROE high ranked; bottom 20% BUY, top 20% SELL, rest HOLD.
Label:  12-month return minus the median return of the universe; BUY if > +5%, SELL if < -5%, else HOLD.
Periods: 2016-07 to 2021-12 (earlier data), 2022-01 to 2025-10 (already looked at once in the 2024 test).

Usage: ./venv/bin/python db/validate_value_roe_history.py
"""
import bisect
import csv
import datetime as dt
import math
import statistics
from collections import defaultdict
from pathlib import Path

import psycopg

from dbconfig import TARGET
BAND = 0.05
LAG_DAYS = 90
OUT = Path(__file__).resolve().parent.parent / "data" / "backtest" / "value_roe_history_rows.csv"
SPLIT = "2022-01-01"


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.id, s.symbol, COALESCE(s.segment,'') FROM securities s""")
        meta = {sid: (sym, seg) for sid, sym, seg in cur.fetchall()}
        cur.execute("""SELECT security_id, fiscal_year_end, equity_capital_cr, reserves_cr, net_profit_cr, face_value
                       FROM annual_history_screener
                       WHERE equity_capital_cr IS NOT NULL AND reserves_cr IS NOT NULL
                         AND net_profit_cr IS NOT NULL AND face_value > 0
                       ORDER BY security_id, fiscal_year_end""")
        fin = defaultdict(list)
        for sid, fye, cap, res, ni, fv in cur.fetchall():
            book = float(cap) + float(res)
            fin[sid].append((fye, book, float(ni), float(cap) * 1e7 / float(fv)))
        cur.execute("SELECT security_id, trade_date, close_price FROM prices_daily WHERE close_price > 0 "
                    "ORDER BY security_id, trade_date")
        px_dates, px_vals = defaultdict(list), defaultdict(list)
        for sid, d, p in cur.fetchall():
            px_dates[sid].append(d)
            px_vals[sid].append(float(p))

    def close_on_or_before(sid, day):
        ds = px_dates.get(sid)
        if not ds:
            return None
        i = bisect.bisect_right(ds, day) - 1
        return px_vals[sid][i] if i >= 0 else None

    months = []
    d = dt.date(2016, 7, 1)
    while d <= dt.date(2025, 10, 1):
        months.append(d)
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)

    rows = []
    for t in months:
        t_fwd = t + dt.timedelta(days=365)
        t_cut = t - dt.timedelta(days=LAG_DAYS)
        cand = []
        for sid, records in fin.items():
            if meta.get(sid, ("", ""))[1] == "bank_nbfc":
                continue
            avail = [r for r in records if r[0] <= t_cut]
            if not avail:
                continue
            fye, book, ni, shares = avail[-1]
            if book <= 0 or shares <= 0:
                continue
            p0 = close_on_or_before(sid, t)
            p1 = close_on_or_before(sid, t_fwd)
            if not p0 or not p1:
                continue
            pb = p0 / (book * 1e7 / shares)
            roe = ni / book
            if pb <= 0:
                continue
            cand.append((sid, pb, roe, p1 / p0 - 1))
        if len(cand) < 50:
            continue
        rank_pb = {c[0]: i + 1 for i, c in enumerate(sorted(cand, key=lambda c: c[1]))}
        rank_roe = {c[0]: i + 1 for i, c in enumerate(sorted(cand, key=lambda c: -c[2]))}
        ordered = sorted(cand, key=lambda c: rank_pb[c[0]] + rank_roe[c[0]])
        n = len(ordered)
        k = n // 5
        bench = statistics.median(c[3] for c in ordered)
        for i, (sid, pb, roe, ret) in enumerate(ordered):
            call = "BUY" if i < k else "SELL" if i >= n - k else "HOLD"
            excess = ret - bench
            label = "BUY" if excess > BAND else "SELL" if excess < -BAND else "HOLD"
            rows.append({"as_of": t.isoformat(), "symbol": meta[sid][0], "pb": round(pb, 3),
                         "roe": round(roe, 4), "ret_12m": round(ret, 4), "excess": round(excess, 4),
                         "call": call, "label": label})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(f"months {len({r['as_of'] for r in rows})}, observations {len(rows)}")
    for name, sub in [("earlier 2016-07..2021-12", [r for r in rows if r["as_of"] < SPLIT]),
                      ("later 2022-01..2025-10", [r for r in rows if r["as_of"] >= SPLIT]),
                      ("all months", rows)]:
        if not sub:
            continue
        print(f"== {name}  n={len(sub)}")
        base = {c: sum(r["label"] == c for r in sub) / len(sub) for c in ("BUY", "HOLD", "SELL")}
        for c in ("BUY", "SELL"):
            calls = [r for r in sub if r["call"] == c]
            if not calls:
                continue
            hit = sum(r["label"] == c for r in calls) / len(calls)
            se = math.sqrt(hit * (1 - hit) / len(calls))
            print(f"   {c:4s} calls n={len(calls):5d} hit {hit:.1%} (95% CI {hit-1.96*se:.1%}-{hit+1.96*se:.1%}) "
                  f"base {base[c]:.1%} lift {100*(hit-base[c]):+.1f} pts")


if __name__ == "__main__":
    main()
