"""Technical analysis per stock: /api/technical/{symbol}.

All numbers are plain code on stored daily data in prices_daily (and the 52-week range).
No model or AI text is involved. Missing inputs are reported as "not available", never guessed.
Read-only on the database.
"""
import datetime as dt
import math

from fastapi import APIRouter, HTTPException

from pg import connect

technical_bp = APIRouter(prefix="/api", tags=["technical"])

LOOKBACK = 320          # rows fetched, enough for SMA 200 with room for the cross check
PIVOT_SPAN = 5          # a swing high or low must be the extreme over 5 days each side
LEVEL_BAND = 0.015      # levels within 1.5 percent of each other are merged


def _sma(values, n):
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def _ema_series(values, n):
    if len(values) < n:
        return []
    k = 2 / (n + 1)
    out = [sum(values[:n]) / n]
    for v in values[n:]:
        out.append(v * k + out[-1] * (1 - k))
    return out  # aligned to the end of values


def _rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains, losses = [], []
    for a, b in zip(closes[:-1], closes[1:]):
        d = b - a
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_g = sum(gains[:n]) / n
    avg_l = sum(losses[:n]) / n
    for g, l in zip(gains[n:], losses[n:]):
        avg_g = (avg_g * (n - 1) + g) / n
        avg_l = (avg_l * (n - 1) + l) / n
    if avg_l == 0:
        return 100.0
    return 100 - 100 / (1 + avg_g / avg_l)


def _macd(closes):
    e12 = _ema_series(closes, 12)
    e26 = _ema_series(closes, 26)
    if not e26:
        return None
    # align the two series at the end
    e12 = e12[-len(e26):]
    line = [a - b for a, b in zip(e12, e26)]
    sig = _ema_series(line, 9)
    if not sig:
        return None
    macd_now = line[-1]
    signal_now = sig[-1]
    hist_now = macd_now - signal_now
    hist_prev = (line[-2] - sig[-2]) if len(sig) > 1 and len(line) > 1 else None
    return {"macd": macd_now, "signal": signal_now, "histogram": hist_now, "histogram_prev": hist_prev}


def _pivots(highs, lows, dates):
    hs, ls = [], []
    n = len(highs)
    for i in range(PIVOT_SPAN, n - PIVOT_SPAN):
        window_h = highs[i - PIVOT_SPAN:i + PIVOT_SPAN + 1]
        window_l = lows[i - PIVOT_SPAN:i + PIVOT_SPAN + 1]
        if highs[i] is not None and highs[i] == max(window_h):
            hs.append((i, highs[i], dates[i]))
        if lows[i] is not None and lows[i] == min(window_l):
            ls.append((i, lows[i], dates[i]))
    return hs, ls


def _merge_levels(levels):
    levels = sorted(levels)
    merged = []
    for p in levels:
        if merged and abs(p - merged[-1][-1]) / merged[-1][-1] <= LEVEL_BAND:
            merged[-1].append(p)
        else:
            merged.append([p])
    return [sum(g) / len(g) for g in merged]


def _round(x, nd=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), nd)


def analyse(rows, range_52w):
    """rows: list of (trade_date, open, high, low, close, volume) ascending by date."""
    if len(rows) < 30:
        raise ValueError("fewer than 30 daily rows")
    dates = [r[0] for r in rows]
    opens = [None if r[1] is None else float(r[1]) for r in rows]
    highs = [None if r[2] is None else float(r[2]) for r in rows]
    lows = [None if r[3] is None else float(r[3]) for r in rows]
    closes = [float(r[4]) for r in rows]
    vols = [None if r[5] is None else float(r[5]) for r in rows]
    price = closes[-1]
    as_of = dates[-1]
    # rows added by the daily close job have only a close; use it for swing points where high or low is missing
    highs_p = [h if h is not None else c for h, c in zip(highs, closes)]
    lows_p = [l if l is not None else c for l, c in zip(lows, closes)]

    sma20 = _sma(closes, 20)
    sma50 = _sma(closes, 50)
    sma200 = _sma(closes, 200)
    ema20 = (_ema_series(closes, 20) or [None])[-1]
    rsi = _rsi(closes, 14)
    macd = _macd(closes)

    # golden / death cross in the last 5 sessions
    cross = None
    if len(closes) >= 205:
        for back in range(0, 5):
            end = len(closes) - back
            a = _sma(closes[:end], 50)
            b = _sma(closes[:end], 200)
            a2 = _sma(closes[:end - 1], 50)
            b2 = _sma(closes[:end - 1], 200)
            if None not in (a, b, a2, b2):
                if a2 <= b2 and a > b:
                    cross = "golden cross in the last 5 sessions"
                    break
                if a2 >= b2 and a < b:
                    cross = "death cross in the last 5 sessions"
                    break

    # trend from pivots over the last 120 sessions
    start = max(0, len(rows) - 120)
    ph, pl = _pivots(highs_p[start:], lows_p[start:], dates[start:])
    trend = "sideways"
    if len(ph) >= 2 and len(pl) >= 2:
        hh = ph[-1][1] > ph[-2][1]
        hl = pl[-1][1] > pl[-2][1]
        lh = ph[-1][1] < ph[-2][1]
        ll = pl[-1][1] < pl[-2][1]
        if hh and hl:
            trend = "uptrend (higher highs and higher lows)"
        elif lh and ll:
            trend = "downtrend (lower highs and lower lows)"

    # support and resistance from swing points and moving averages
    all_ph, all_pl = _pivots(highs_p, lows_p, dates)
    swing_highs = [p[1] for p in all_ph]
    swing_lows = [p[1] for p in all_pl]
    candidates = swing_highs + swing_lows
    for ma in (sma20, sma50, sma200):
        if ma:
            candidates.append(ma)
    if range_52w:
        candidates += [range_52w[0], range_52w[1]]
    levels = _merge_levels([c for c in candidates if c and c > 0])
    resistance = sorted([l for l in levels if l > price * 1.001])
    support = sorted([l for l in levels if l < price * 0.999], reverse=True)

    # volume against its 20-session average
    vol_now = vols[-1]
    vol_avg = None
    recent = [v for v in vols[-20:] if v is not None]
    if vol_now is not None and len(recent) >= 15:
        vol_avg = sum(recent) / len(recent)
    vol_ratio = (vol_now / vol_avg) if (vol_now is not None and vol_avg) else None

    # candlestick check on the last session, only if OHLC is stored
    candle = "not available (open, high or low not stored for the last session)"
    o, h, l, c = opens[-1], highs[-1], lows[-1], closes[-1]
    if None not in (o, h, l):
        body = abs(c - o)
        rng = max(h - l, 1e-9)
        upper = h - max(o, c)
        lower = min(o, c) - l
        if body / rng < 0.1:
            candle = "doji (indecision)"
        elif lower > 2 * body and upper < body:
            candle = "hammer (possible bounce at support)"
        elif upper > 2 * body and lower < body:
            candle = "shooting star (possible rejection at resistance)"
        elif len(closes) >= 2 and opens[-2] is not None and closes[-2] is not None:
            po, pc = opens[-2], closes[-2]
            if c > o and pc < po and c >= po and o <= pc:
                candle = "bullish engulfing"
            elif c < o and pc > po and c <= po and o >= pc:
                candle = "bearish engulfing"
            else:
                candle = "no notable pattern"
        else:
            candle = "no notable pattern"

    # bias from the rules above
    score = 0
    if sma50 and sma200:
        score += 1 if price > sma50 > sma200 else -1 if price < sma50 < sma200 else 0
    if rsi is not None:
        score += 1 if rsi > 55 else -1 if rsi < 45 else 0
    if macd:
        score += 1 if macd["histogram"] > 0 else -1
    bias = "bullish" if score >= 2 else "bearish" if score <= -2 else "neutral / consolidating"

    r1 = resistance[0] if resistance else None
    r2 = resistance[1] if len(resistance) > 1 else None
    s1 = support[0] if support else None
    s2 = support[1] if len(support) > 1 else None

    notes = []
    if vol_now is None:
        notes.append("volume not stored for the last session")
    if range_52w is None:
        notes.append("52-week range not stored")

    return {
        "as_of": as_of.isoformat(),
        "price": _round(price),
        "bias": bias,
        "score": score,
        "trend": trend,
        "moving_averages": {
            "sma20": _round(sma20), "sma50": _round(sma50), "sma200": _round(sma200), "ema20": _round(ema20),
            "position": ("above 50 and 200" if sma50 and sma200 and price > sma50 > sma200 else
                         "below 50 and 200" if sma50 and sma200 and price < sma50 < sma200 else "mixed"),
            "cross": cross or "none in the last 5 sessions",
        },
        "momentum": {
            "rsi14": _round(rsi, 1),
            "rsi_state": None if rsi is None else ("overbought" if rsi > 70 else "oversold" if rsi < 30 else
                                                    "above 50" if rsi > 50 else "below 50"),
            "macd": None if not macd else {k: _round(v, 3) for k, v in macd.items()},
            "macd_state": None if not macd else ("histogram positive" if macd["histogram"] > 0 else "histogram negative"),
        },
        "volume": {
            "last": vol_now,
            "avg20": _round(vol_avg, 0),
            "ratio": _round(vol_ratio, 2),
            "state": "not available" if vol_ratio is None else
                     ("above average" if vol_ratio >= 1.5 else "below average" if vol_ratio <= 0.7 else "normal"),
        },
        "pattern": candle,
        "levels": {
            "resistance_2": _round(r2), "resistance_1": _round(r1),
            "support_1": _round(s1), "support_2": _round(s2),
            "high_52w": _round(range_52w[1]) if range_52w else None,
            "low_52w": _round(range_52w[0]) if range_52w else None,
        },
        "scenarios": {
            "bullish": None if r1 is None else {
                "trigger": f"close above {_round(r1)}",
                "target": _round(r2) if r2 else "no resistance above the next level",
                "invalidation": _round(s1) if s1 else "no support below",
            },
            "bearish": None if s1 is None else {
                "trigger": f"close below {_round(s1)}",
                "target": _round(s2) if s2 else "no support below the next level",
                "invalidation": _round(r1) if r1 else "no resistance above",
            },
        },
        "notes": notes,
        "disclaimer": "Chart reading from stored daily data. Conditional levels, not a forecast or advice.",
    }


@technical_bp.get("/technical/{symbol}")
def technical(symbol: str):
    sym = symbol.strip().upper()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM securities WHERE symbol = %s", (sym,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, f"{sym} is not in the database")
        sid = row[0]
        cur.execute("""SELECT trade_date, open_price, high_price, low_price, close_price, volume
                       FROM prices_daily WHERE security_id = %s AND close_price IS NOT NULL
                       ORDER BY trade_date DESC LIMIT %s""", (sid, LOOKBACK))
        rows = list(reversed(cur.fetchall()))
        cur.execute("SELECT low_52w, high_52w FROM price_ranges_52w WHERE security_id = %s", (sid,))
        r = cur.fetchone()
    range_52w = (float(r[0]), float(r[1])) if r and r[0] and r[1] else None
    if len(rows) < 30:
        raise HTTPException(422, f"{sym} has {len(rows)} daily rows; at least 30 are needed")
    out = analyse(rows, range_52w)
    out["symbol"] = sym
    # live price from the Google Sheet feed (today's quote); the indicators above use closes up to the last completed session
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT price, quoted_at FROM price_quotes WHERE security_id = %s AND source = 'google_sheet'
                       ORDER BY quoted_at DESC LIMIT 1""", (sid,))
        live = cur.fetchone()
    out["live_price"] = _round(float(live[0])) if live and live[0] is not None else None
    out["live_as_of"] = live[1].isoformat(timespec="minutes") if live else None
    out["generated_at"] = dt.datetime.now().isoformat(timespec="seconds")
    return out
