"""Historical test of the frozen rule value_roe_v1 (see db/forward_log.py). Rule is NOT changed here.

Point-in-time inputs at each month-end t:
    fundamentals  latest annual_financials row with fiscal_year_end <= t - 90 days (reporting lag)
    price         close on or before t
    shares        approximated as today's market cap / today's close (share count not stored; splits
                  and dilution make this approximate, so P/B is approximate)
Rule:   P/B low + ROE high ranks well; bottom 20% BUY, top 20% SELL, rest HOLD (same as live rule)
Label:  12-month return minus the median return of the universe, BUY if > +5%, SELL if < -5%, else HOLD
Split:  2022-04 to 2023-12 and 2024-01 to 2025-10 (rule was never tuned on this data)

Writes data/backtest/value_roe_rows.csv and prints lift per call against its base rate.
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
OUT = Path(__file__).resolve().parent.parent / "data" / "backtest" / "value_roe_rows.csv"
SPLIT = "2024-01-01"


def main():
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.id, s.symbol, f.market_cap_cr, p.close_price, COALESCE(s.segment,'')
                       FROM securities s JOIN stock_final f ON f.security_id = s.id
                       JOIN LATERAL (SELECT close_price FROM prices_daily d WHERE d.security_id = s.id
                                     ORDER BY trade_date DESC LIMIT 1) p ON true""")
        meta = {sid: (sym, mcap, px, seg) for sid, sym, mcap, px, seg in cur.fetchall()}
        cur.execute("""SELECT security_id, fiscal_year_end, total_equity_cr, net_income_cr
                       FROM annual_financials WHERE total_equity_cr IS NOT NULL AND net_income_cr IS NOT NULL
                       ORDER BY security_id, fiscal_year_end""")
        fin = defaultdict(list)
        for sid, fye, eq, ni in cur.fetchall():
            fin[sid].append((fye, float(eq), float(ni)))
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

    # shares = market cap (INR) / close; market cap is in crore (1 crore = 1e7 INR)
    shares = {}
    for sid, (sym, mcap, px, seg) in meta.items():
        if mcap and px and float(px) > 0 and float(mcap) > 0:
            shares[sid] = float(mcap) * 1e7 / float(px)

    months = []
    d = dt.date(2022, 4, 1)
    while d <= dt.date(2025, 10, 1):
        months.append(d)
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)

    rows = []
    for t in months:
        t_fwd = t + dt.timedelta(days=365)
        t_cut = t - dt.timedelta(days=LAG_DAYS)
        cand = []
        for sid, records in fin.items():
            if sid not in shares or meta[sid][3] == "bank_nbfc":
                continue
            avail = [r for r in records if r[0] <= t_cut]
            if not avail:
                continue
            fye, eq, ni = avail[-1]
            if eq <= 0:
                continue
            p0 = close_on_or_before(sid, t)
            p1 = close_on_or_before(sid, t_fwd)
            if not p0 or not p1:
                continue
            book_ps = eq * 1e7 / shares[sid]
            pb = p0 / book_ps
            roe = ni / eq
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
    for name, sub in [("in-sample 2022-04..2023-12", [r for r in rows if r["as_of"] < SPLIT]),
                      ("out-of-sample 2024-01..2025-10", [r for r in rows if r["as_of"] >= SPLIT])]:
        if not sub:
            continue
        print(f"== {name}  n={len(sub)}")
        base = {c: sum(r["label"] == c for r in sub) / len(sub) for c in ("BUY", "HOLD", "SELL")}
        for c in ("BUY", "SELL", "HOLD"):
            calls = [r for r in sub if r["call"] == c]
            if not calls:
                continue
            hit = sum(r["label"] == c for r in calls) / len(calls)
            se = math.sqrt(hit * (1 - hit) / len(calls))
            print(f"   {c:4s} calls n={len(calls):5d} hit {hit:.1%} (95% CI {hit-1.96*se:.1%}-{hit+1.96*se:.1%}) "
                  f"base {base[c]:.1%} lift {100*(hit-base[c]):+.1f} pts")


if __name__ == "__main__":
    main()
