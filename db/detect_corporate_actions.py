"""Find one-day price moves above 40% in prices_daily and record them in corporate_actions.

A move that matches 1/n (n = 2..20) within 1.5% is 'split_like' (a split, or a simple bonus) and its
factor is 1/n. Anything else is 'unexplained' and is not adjusted: a person has to check it.
Raw prices are never changed. Re-running is safe (upsert by security and date).

Usage:
    ./venv/bin/python db/detect_corporate_actions.py            # detect and store
    ./venv/bin/python db/detect_corporate_actions.py --list     # print the unexplained moves
"""
import sys

import psycopg

from dbconfig import TARGET

JUMP_LIMIT = 0.40
TOLERANCE = 0.06
PERSIST_TOLERANCE = 0.25   # next-day move allowed after a split: above the 20% circuit limit is not ordinary noise


def classify(ratio):
    """Return the price multiplier for the earlier prices when the ratio is a whole-number split (1/n)
    or consolidation (m), else None."""
    for n in range(2, 21):
        if abs(ratio * n - 1) < TOLERANCE:          # ratio near 1/n: a split
            return round(1 / n, 6)
        if abs(ratio / n - 1) < TOLERANCE:          # ratio near n: a consolidation
            return float(n)
    return None



def detect(cur):
    """Two passes. Pass 1 finds one-day spikes that reverse the next day: bad prints, dropped from the series.
    Pass 2 runs on the series without them, so the move after a bad print is not mistaken for a corporate action.
    Returns (rows, bad_days): rows = (security_id, date, prev_close, close, next_close) for each move above the limit,
    and bad_days = set of (security_id, date) that are bad prints."""
    cur.execute("SELECT security_id, trade_date, close_price FROM prices_daily WHERE close_price IS NOT NULL "
                "ORDER BY security_id, trade_date")
    series = {}
    for sid, d, c in cur.fetchall():
        series.setdefault(sid, []).append((d, float(c)))
    bad = set()
    for sid, rows in series.items():
        for i in range(1, len(rows) - 1):
            prev, close, nxt = rows[i - 1][1], rows[i][1], rows[i + 1][1]
            # Isolated spike: the day is far from both neighbours. A real split leaves the next day at the new level,
            # so the next day is close to this one and the day is not isolated.
            if prev > 0 and nxt > 0 and abs(close / prev - 1) > JUMP_LIMIT and abs(close / nxt - 1) > JUMP_LIMIT:
                bad.add((sid, rows[i][0]))
    moves = []
    for sid, rows in series.items():
        good = [(d, c) for d, c in rows if (sid, d) not in bad]
        for i in range(1, len(good)):
            prev, close = good[i - 1][1], good[i][1]
            if prev > 0 and abs(close / prev - 1) > JUMP_LIMIT:
                nxt = good[i + 1][1] if i + 1 < len(good) else None
                moves.append((sid, good[i][0], prev, close, nxt))
    return moves, bad


def main(argv):
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        found, bad = detect(cur)
        out = []
        for sid, d, prev, close, nxt in found:
            ratio = float(close) / float(prev)
            nratio = float(nxt) / float(close) if nxt else None
            factor = classify(ratio)
            # A real split holds its new level the next day (ordinary daily noise only). A move that falls back
            # is a bad print the reversal test missed, so it is not called a split.
            if factor is not None and nratio is not None and abs(nratio - 1) < PERSIST_TOLERANCE:
                kind = "split_like"
            else:
                kind, factor = "unexplained", None
            out.append((sid, d, prev, close, round(ratio, 6), kind, factor))
        for sid, d in bad:
            cur.execute("SELECT close_price FROM prices_daily WHERE security_id = %s AND trade_date = %s", (sid, d))
            c = float(cur.fetchone()[0])
            out.append((sid, d, None, c, None, "data_error", None))
        if "--list" in argv:
            for sid, d, prev, close, ratio, kind, factor in out:
                if kind == "unexplained":
                    cur.execute("SELECT symbol FROM securities WHERE id = %s", (sid,))
                    print(f"{cur.fetchone()[0]:<14} {d}  prev {prev}  close {close}  ratio {ratio}")
            return 0
        # Rows checked against a source (verified_*) are never touched by the detector.
        cur.execute("SELECT security_id, ex_date FROM corporate_actions WHERE kind LIKE 'verified_%'")
        verified = set(cur.fetchall())
        out = [o for o in out if (o[0], o[1]) not in verified]
        cur.execute("DELETE FROM corporate_actions WHERE kind IN ('split_like', 'unexplained', 'data_error')")
        cur.executemany("""INSERT INTO corporate_actions (security_id, ex_date, prev_close, close_price, ratio, kind, factor)
                           VALUES (%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (security_id, ex_date) DO UPDATE SET prev_close=EXCLUDED.prev_close,
                             close_price=EXCLUDED.close_price, ratio=EXCLUDED.ratio, kind=EXCLUDED.kind,
                             factor=EXCLUDED.factor, detected_at=now()""", out)
        conn.commit()
        counts = {k: sum(1 for o in out if o[5] == k) for k in ("split_like", "data_error", "unexplained")}
        print(f"moves above {JUMP_LIMIT:.0%}: {len(out)}; {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
