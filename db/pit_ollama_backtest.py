"""Point-in-time test of Ollama conviction against the next 12 months of returns.

For each sampled month D, every sampled stock is scored with the production prompt and both models, using only
data known on D (prices/volume up to D, Screener fundamentals filed by D-6 months). The forward return is the
12-month price return after D. Results go to data/backtest/pit_ollama_rows.csv (appended as they finish).
Summary (rank IC and top-minus-bottom spread, all / confident / quality alone) is printed and saved.

Usage: ./venv/bin/python db/pit_ollama_backtest.py [--per-date 100] [--run]   (without --run: summary of saved rows)
"""
import argparse
import asyncio
import csv
import datetime as dt
import glob
import logging
import os
import random
import sys

import numpy as np
import pandas as pd
import psycopg

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "db"))
sys.path.insert(0, os.path.join(ROOT, "assets"))
import backtest_conviction as bc  # noqa: E402
from ollama_conviction_engine import analyze_stock_conviction, combine_models, OLLAMA_MODELS  # noqa: E402

DATES = [dt.date(2017, 6, 1), dt.date(2018, 1, 1), dt.date(2018, 9, 1), dt.date(2019, 5, 1),
         dt.date(2020, 1, 1), dt.date(2020, 9, 1), dt.date(2021, 5, 1), dt.date(2022, 1, 1),
         dt.date(2022, 9, 1), dt.date(2023, 5, 1), dt.date(2024, 1, 1), dt.date(2024, 9, 1)]
OUT = os.path.join(ROOT, "data", "backtest", "pit_ollama_rows.csv")
LOG = os.path.join(ROOT, "logs", "pit_backtest.log")
FIELDS = ["as_of", "symbol", "price", "conviction_a", "conviction_b", "combined", "confident", "quality", "fwd_pct"]
logging.basicConfig(filename=LOG, level=logging.INFO, format="%(asctime)s %(message)s")


def load_prices():
    with psycopg.connect(bc.TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.symbol, p.trade_date, p.close_price, p.volume, p.high_price, p.low_price
                       FROM prices_daily p JOIN securities s ON s.id = p.security_id ORDER BY s.symbol, p.trade_date""")
        rows = cur.fetchall()
    px = {}
    for sym, d, c, v, h, l in rows:
        px.setdefault(sym, []).append((d, float(c), float(v or 0), float(h or 0), float(l or 0)))
    return px


def on_or_before(series, d):
    lo, hi, best = 0, len(series) - 1, None
    while lo <= hi:
        m = (lo + hi) // 2
        if series[m][0] <= d:
            best = m; lo = m + 1
        else:
            hi = m - 1
    return best


def point_in_time(symbol, series, screen, D):
    """Inputs for symbol on date D, from data known on D only."""
    i0 = on_or_before(series, D)
    if i0 is None or series[i0][0] < D - dt.timedelta(days=10) or i0 < 1:
        return None
    i1 = on_or_before(series, D + dt.timedelta(days=365))
    if i1 is None or series[i1][0] < D + dt.timedelta(days=355):
        return None
    window = [x for x in series[: i0 + 1] if x[0] >= D - dt.timedelta(days=365)]
    if len(window) < 100:
        return None
    d0, price, volume = series[i0][0], series[i0][1], series[i0][2]
    prev = series[i0 - 1][1]
    day_change = (price / prev - 1) * 100 if prev else 0.0
    high = max(x[3] for x in window)
    low = min(x[4] for x in window if x[4] > 0)
    s = screen
    f = bc.factors(s, D)
    qual = bc.score(f) if f else None
    if qual is None:
        return None
    fwd = (series[i1][1] / price - 1) * 100
    fundamentals = {
        "quality_score": round(qual, 2),
        "roe_pct": f.get("roe_current"), "roce_pct": f.get("roce"),
        "profit_cagr_3y": f.get("profit_cagr_3y"), "sales_cagr_3y": f.get("sales_cagr_3y"),
        "debt_to_equity": f.get("debt_to_equity"), "roic_pct": None, "promoter_pct": None,
        "stock_pe": None, "industry_pe": None, "price_to_book": None,
    }
    return {"price": price, "day_change": day_change, "high": high, "low": low, "volume": volume,
            "fundamentals": fundamentals, "qual": qual, "fwd": fwd}


async def score(symbol, inp):
    outs = []
    for m in range(len(OLLAMA_MODELS)):
        outs.append(await analyze_stock_conviction(
            symbol=symbol, price=inp["price"], day_change=inp["day_change"], high_52w=inp["high"],
            low_52w=inp["low"], volume=inp["volume"], market_cap=None,
            model=OLLAMA_MODELS[m], fundamentals=inp["fundamentals"]))
    return combine_models(symbol, outs)


async def run(per_date: int):
    px = load_prices()
    screens = {}
    for path in glob.glob(os.path.join(ROOT, "data", "screener", "*.json")):
        sym = os.path.basename(path)[:-5]
        try:
            s = bc.load_screener(path)
        except Exception:
            s = None
        if s and sym in px:
            screens[sym] = s
    done = set()
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                done.add((r["as_of"], r["symbol"]))
    new_file = not os.path.exists(OUT)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for di, D in enumerate(DATES):
            rng = random.Random(1000 + di)
            universe = [s for s in sorted(screens) if (D.isoformat(), s) not in done]
            sample = rng.sample(universe, min(per_date, len(universe)))
            logging.info(f"date {D}: sampling {len(sample)} stocks")
            for k, sym in enumerate(sample, 1):
                inp = point_in_time(sym, px[sym], screens[sym], D)
                if inp is None:
                    continue
                res = await score(sym, inp)
                if res.get("status") != "success":
                    logging.info(f"{D} {sym}: {res.get('status')}")
                    continue
                w.writerow({"as_of": D.isoformat(), "symbol": sym, "price": round(inp["price"], 2),
                            "conviction_a": res.get("conviction_a"), "conviction_b": res.get("conviction_b"),
                            "combined": res.get("conviction"), "confident": res.get("confident"),
                            "quality": inp["qual"], "fwd_pct": round(inp["fwd"], 2)})
                fh.flush()
                if k % 10 == 0:
                    logging.info(f"{D}: {k}/{len(sample)}")
    logging.info("run complete")


def summarize():
    if not os.path.exists(OUT):
        print("no rows yet")
        return
    df = pd.read_csv(OUT)
    df["confident"] = df["confident"].astype(str).str.lower() == "true"
    rows = []
    for D, g in df.groupby("as_of"):
        if len(g) < 30:
            continue
        def ic(col, sub):
            x = sub.dropna(subset=[col, "fwd_pct"])
            return x[col].rank().corr(x["fwd_pct"].rank()) if len(x) >= 20 else np.nan
        def spread(col, sub):
            x = sub.dropna(subset=[col, "fwd_pct"])
            if len(x) < 20:
                return np.nan
            q = pd.qcut(x[col].rank(method="first"), 5, labels=False)
            return x.loc[q == 4, "fwd_pct"].mean() - x.loc[q == 0, "fwd_pct"].mean()
        conf = g[g["confident"]]
        rows.append({"as_of": D, "n": len(g), "n_confident": len(conf),
                     "ic_combined": ic("combined", g), "ic_confident": ic("combined", conf),
                     "ic_quality": ic("quality", g),
                     "spread_combined": spread("combined", g), "spread_confident": spread("combined", conf),
                     "spread_quality": spread("quality", g)})
    res = pd.DataFrame(rows)
    print(res.round(3).to_string(index=False))
    print()
    for c in ["ic_combined", "ic_confident", "ic_quality", "spread_combined", "spread_confident", "spread_quality"]:
        v = res[c].dropna()
        pos = (v > 0).mean() if c.startswith("spread") or c.startswith("ic") else np.nan
        print(f"{c:18s} mean {v.mean():+.3f}  months positive {pos:.2f}  (n={len(v)})")
    res.to_csv(os.path.join(ROOT, "data", "backtest", "pit_ollama_summary.csv"), index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-date", type=int, default=100)
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()
    if args.run:
        asyncio.run(run(args.per_date))
    else:
        summarize()
