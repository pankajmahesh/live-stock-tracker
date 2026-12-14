"""Forward record for the bullish Top 15 rule, written to signal_forward_log under a frozen rule_id.

Each run writes one BUY row per Top 15 pick and one HOLD row for every other stock in the rule's universe.
The HOLD rows are the benchmark: forward scoring takes the median return of the whole run as the benchmark.
The logic is the same as approved_screen_bullish_v1 (db/bullish_top15_rule.py). Frozen: a change to the
logic needs a new rule_id.

Usage:
    ./venv/bin/python db/bullish_forward.py                 # snapshot as of today
    ./venv/bin/python db/bullish_forward.py 2027-01-01      # snapshot as of a given date
"""
import datetime as dt
import sys

import psycopg

from bullish_top15_rule import (TOP_N, bias_as_of, load_prices, month_features, qualifies)
from hpe_backtest import load_annual
from dbconfig import TARGET

RULE_ID = "bullish_top15_fwd_v1"
RULE_TEXT = ("Bullish Top 15 (db/bullish_top15_rule.py, same logic as approved_screen_bullish_v1). "
             "Universe: active stocks with fundamentals. Fundamentals gates plus a bullish technical read; the "
             f"top {TOP_N} by 12-1 month momentum are BUY, every other universe stock is HOLD (benchmark). "
             "No SELL calls. Horizons 3, 6, 12 months; benchmark = median return of the run's universe.")


def snapshot(conn, as_of: dt.date) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM signal_forward_log WHERE rule_id = %s AND as_of_date = %s LIMIT 1",
                    (RULE_ID, as_of))
        if cur.fetchone():
            print(f"{RULE_ID}: run for {as_of} already exists; not overwritten")
            return 0
        by_sid = load_annual(cur)
        cur.execute("SELECT id FROM securities WHERE COALESCE(is_active, true)")
        active = {r[0] for r in cur.fetchall()}
        feats = {s: f for s, f in month_features(cur, by_sid, as_of, need_fwd=False).items() if s in active}
        if len(feats) < 50:
            print(f"only {len(feats)} active stocks have data for {as_of}; not writing a run")
            return 0
        prices = load_prices(cur)
        scores = {sid: bias_as_of(prices.get(sid, []), as_of) for sid in feats}
        passers = [s for s, f in feats.items() if qualifies(f, scores[s])]
        picks = set(sorted(passers, key=lambda s: feats[s]["momentum"], reverse=True)[:TOP_N])
        if len(picks) < TOP_N:
            print(f"only {len(picks)} picks for {as_of}; not writing a run")
            return 0
        ids = list(feats)
        cur.execute("""SELECT s.id, s.symbol, f.roe,
                              (SELECT price_to_book FROM screener_top_ratios r WHERE r.security_id = s.id
                               ORDER BY as_of_date DESC LIMIT 1)
                       FROM securities s JOIN stock_final f ON f.security_id = s.id
                       WHERE s.id = ANY(%s)""", (ids,))
        meta = {sid: (sym, roe, pb) for sid, sym, roe, pb in cur.fetchall()}
        # Raw closes, the same basis the forward scoring uses (not the split-adjusted series).
        cur.execute("""SELECT DISTINCT ON (security_id) security_id, close_price FROM prices_daily
                       WHERE security_id = ANY(%s) AND trade_date <= %s AND close_price IS NOT NULL
                       ORDER BY security_id, trade_date DESC""", (ids, as_of))
        raw_close = {sid: float(c) for sid, c in cur.fetchall()}
        order = sorted(ids, key=lambda s: feats[s]["momentum"], reverse=True)
        rank = {sid: i + 1 for i, sid in enumerate(order)}
        out = []
        for sid in ids:
            if sid not in meta:
                continue
            sym, roe, pb = meta[sid]
            if sid not in raw_close:
                continue
            call = "BUY" if sid in picks else "HOLD"
            out.append((RULE_ID, RULE_TEXT, as_of, sid, sym, call,
                        float(pb) if pb is not None else None,
                        float(roe) * 100 if roe is not None else None,
                        rank[sid], raw_close[sid]))
        cur.executemany("""INSERT INTO signal_forward_log (rule_id, rule_text, as_of_date, security_id, symbol, call,
                               pb_ratio, roe_pct, rank_score, price_at_call)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (rule_id, as_of_date, security_id) DO NOTHING""", out)
    conn.commit()
    buys = sum(1 for o in out if o[5] == "BUY")
    print(f"{RULE_ID} run {as_of}: universe {len(out)}, BUY {buys}, HOLD {len(out) - buys}")
    return len(out)


def main(argv):
    as_of = dt.date.fromisoformat(argv[0]) if argv else dt.date.today()
    with psycopg.connect(TARGET) as conn:
        snapshot(conn, as_of)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
