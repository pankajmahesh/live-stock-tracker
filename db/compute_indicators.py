"""Compute technical indicators from prices_daily into indicators_daily.

Indicators: RSI(14, Wilder), MACD(12, 26, 9), Bollinger bands (20, 2 std, population),
SMA20, SMA50, EMA12. Each row uses only closes up to its own trade_date, so there is no look-ahead.
Usage: ./venv/bin/python db/compute_indicators.py [--days N] [--full]
  default: write the last 30 trade dates (warm-up uses all history); --full writes every date.
"""
import argparse

import numpy as np
import pandas as pd
import psycopg

from dbconfig import TARGET
BATCH = 5000


def rsi_wilder(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    # No losses in the window means RSI 100; no gains and no losses means neutral 50.
    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100.0)
    return rsi.mask((avg_loss == 0) & (avg_gain == 0), 50.0)


def indicators(close: pd.Series) -> pd.DataFrame:
    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    macd_line = ema12 - ema26
    macd_signal = macd_line.ewm(span=9, adjust=False, min_periods=9).mean()
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std(ddof=0)
    return pd.DataFrame({
        "rsi": rsi_wilder(close),
        "macd_line": macd_line,
        "macd_signal": macd_signal,
        "bb_middle": sma20,
        "bb_upper": sma20 + 2 * std20,
        "bb_lower": sma20 - 2 * std20,
        "sma20": sma20,
        "sma50": close.rolling(50).mean(),
        "ema12": ema12,
    })


def main(days: int | None):
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT security_id, trade_date, close_price FROM prices_daily "
                    "WHERE close_price IS NOT NULL ORDER BY security_id, trade_date")
        rows = cur.fetchall()
    px = pd.DataFrame(rows, columns=["security_id", "trade_date", "close"])
    px["close"] = px["close"].astype(float)
    cutoff = None if days is None else sorted(px["trade_date"].unique())[-days]

    out = []
    for sid, g in px.groupby("security_id", sort=False):
        ind = indicators(g["close"].reset_index(drop=True))
        ind.insert(0, "trade_date", g["trade_date"].values)
        ind.insert(0, "security_id", sid)
        if cutoff is not None:
            ind = ind[ind["trade_date"] >= cutoff]
        out.append(ind)
    df = pd.concat(out, ignore_index=True)
    df = df.astype(object).where(df.notna(), None)

    cols = ["security_id", "trade_date", "rsi", "macd_line", "macd_signal", "bb_upper",
            "bb_middle", "bb_lower", "sma20", "sma50", "ema12"]
    sql = (f"INSERT INTO indicators_daily ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
           "ON CONFLICT (security_id, trade_date) DO UPDATE SET "
           + ", ".join(f"{c} = EXCLUDED.{c}" for c in cols[2:]))
    values = [tuple(r) for r in df[cols].itertuples(index=False, name=None)]
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        for i in range(0, len(values), BATCH):
            cur.executemany(sql, values[i:i + BATCH])
        conn.commit()
    print(f"wrote {len(values)} rows to indicators_daily "
          f"({'all dates' if cutoff is None else f'from {cutoff}'}), {px['security_id'].nunique()} securities")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30, help="number of recent trade dates to write")
    ap.add_argument("--full", action="store_true", help="write every trade date")
    a = ap.parse_args()
    main(None if a.full else a.days)
