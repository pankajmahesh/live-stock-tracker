"""Buy / hold / sell label for a stock, built on the historical P/E screen (hpe_v1).

Rule id: hpe_decision_v1. Used by the historical backtest (db/hpe_backtest.py) and, once the backtest is reviewed,
by the Top 15 flyout. Change a threshold only by creating a new rule id; the labels already logged stay as they were.

Inputs, all known on the decision date (no future data):
  gate_a: median year-end P/E of the last 5 years is below today's P/E
  gate_b: net profit rose in each of the last 3 fiscal years
  gate_c: ROCE is higher than it was 3 years ago
  pe:     today's P/E (price / latest published EPS)
  median: 5-year median year-end P/E

Labels:
  BUY   all three gates pass AND P/E is below twice its 5-year median (not an extreme valuation)
  SELL  two or more gates fail, OR P/E is at least twice its 5-year median
  HOLD  everything else

Note: gate_a as approved means today's P/E sits above its own 5-year median, so BUY does not require a discount
to history. (An earlier draft required a 20% discount, which can never be true together with gate_a.)
"""

RULE_ID = "hpe_decision_v1"
SELL_PREMIUM = 2.0        # SELL when P/E >= 2 x median; BUY needs P/E below this
SELL_MIN_FAILS = 2        # SELL when at least this many gates fail


def decide(gate_a: bool, gate_b: bool, gate_c: bool, pe: float | None, median: float | None) -> str:
    if pe is None or median is None or pe <= 0 or median <= 0:
        return "NO_DATA"
    fails = sum(not g for g in (gate_a, gate_b, gate_c))
    if fails >= SELL_MIN_FAILS or pe >= SELL_PREMIUM * median:
        return "SELL"
    if fails == 0 and pe < SELL_PREMIUM * median:
        return "BUY"
    return "HOLD"
