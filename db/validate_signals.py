"""Walk-forward check of BUY / HOLD / SELL calls against a market benchmark.

Definition used (change the constants to change the test):
    benchmark   equal-weight average 12-month return of all stocks with prices (market proxy)
    horizon     12 months forward from each month-end
    label       BUY  if excess return > +BAND, SELL if < -BAND, else HOLD   (BAND = 5%)
    prediction  price-only signal known at the month-end (12-1 momentum):
                top 20% -> BUY, bottom 20% -> SELL, middle -> HOLD

Only price data is used, so every prediction is point in time (no look-ahead).
Writes data/backtest/signal_validation_rows.csv and prints the hit rates.
Usage: python db/validate_signals.py
"""
import csv
import statistics
from collections import defaultdict
from pathlib import Path

import psycopg

from dbconfig import TARGET
HORIZON_DAYS = 365
BAND = 0.05
OUT = Path(__file__).resolve().parent.parent / "data" / "backtest" / "signal_validation_rows.csv"


def load_prices():
    """{security_id: sorted list of (date, close)}"""
    series = defaultdict(list)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT security_id, trade_date, close_price FROM prices_daily "
                    "WHERE close_price > 0 ORDER BY security_id, trade_date")
        for sid, d, p in cur:
            series[sid].append((d, float(p)))
    return series


def price_on_or_before(rows, dates, target):
    """Close on the last trading day on or before target (rows sorted by date)."""
    lo, hi, best = 0, len(dates) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if dates[mid] <= target:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    return None if best is None else rows[best][1]


def month_ends(series):
    days = sorted({d for rows in series.values() for d, _ in rows})
    seen, out = set(), []
    for d in days:
        key = (d.year, d.month)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out[:-1]  # last month has no full forward window


def main():
    import datetime as dt
    series = load_prices()
    dates = {sid: [d for d, _ in rows] for sid, rows in series.items()}
    rows_out = []
    for t in month_ends(series):
        t_fwd = t + dt.timedelta(days=HORIZON_DAYS)
        t_mom_start = t - dt.timedelta(days=365)
        t_mom_end = t - dt.timedelta(days=30)
        fwd, mom = {}, {}
        for sid, rows in series.items():
            d = dates[sid]
            p0 = price_on_or_before(rows, d, t)
            p1 = price_on_or_before(rows, d, t_fwd)
            if p0 is None or p1 is None or d[0] > t - dt.timedelta(days=365):
                continue
            # the forward window must actually reach the horizon date
            if d[-1] < t_fwd - dt.timedelta(days=7):
                continue
            fwd[sid] = p1 / p0 - 1
            a = price_on_or_before(rows, d, t_mom_start)
            b = price_on_or_before(rows, d, t_mom_end)
            if a and b:
                mom[sid] = b / a - 1
        if len(fwd) < 50 or len(mom) < 50:
            continue
        bench = statistics.median(fwd.values())  # median, not mean: skewed returns made the mean pull most labels to SELL
        # rank the momentum signal among stocks that have it
        ranked = sorted(mom, key=mom.get)
        n = len(ranked)
        bottom, top = set(ranked[: n // 5]), set(ranked[-(n // 5):])
        for sid in mom:
            excess = fwd[sid] - bench
            label = "BUY" if excess > BAND else "SELL" if excess < -BAND else "HOLD"
            pred = "BUY" if sid in top else "SELL" if sid in bottom else "HOLD"
            rows_out.append({"as_of": t.isoformat(), "security_id": sid, "fwd_return": round(fwd[sid], 4),
                             "excess": round(excess, 4), "label": label, "prediction": pred})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    total = len(rows_out)
    hits = sum(r["label"] == r["prediction"] for r in rows_out)
    print(f"observations {total} across {len({r['as_of'] for r in rows_out})} month-ends")
    print(f"overall agreement {hits / total:.1%}")
    for cls in ("BUY", "HOLD", "SELL"):
        pred_n = [r for r in rows_out if r["prediction"] == cls]
        if pred_n:
            prec = sum(r["label"] == cls for r in pred_n) / len(pred_n)
            print(f"predicted {cls:4s} n={len(pred_n):6d} correct {prec:.1%}")
    base = max(sum(r["label"] == c for r in rows_out) for c in ("BUY", "HOLD", "SELL")) / total
    print(f"baseline (always the most common label) {base:.1%}")


if __name__ == "__main__":
    main()
