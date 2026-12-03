"""
15-Stock Top Conviction Portfolio (Multi-factor optimized)
Conviction × Quality × Value × Liquidity weighted | Avg conviction: 81.5%

yahoo:   Yahoo Finance ticker (for yfinance) — NSE stocks take a .NS suffix
name:    plain company name (for indianapi.in and NewsAPI queries)
qty/avg: current holding and average cost
stop:    stop-loss price (0 means "no stop set yet")
slot:    1-15 for portfolio slots
"""

PORTFOLIO = {
    "TATAMOTORS": {"yahoo": "TATAMOTORS.NS", "name": "TATAMOTORS", "qty": 5, "avg": 650, "stop": 0, "slot": 1},
    "MARUTI": {"yahoo": "MARUTI.NS", "name": "MARUTI", "qty": 2, "avg": 11500, "stop": 0, "slot": 2},
    "RELIANCE": {"yahoo": "RELIANCE.NS", "name": "RELIANCE", "qty": 4, "avg": 1177, "stop": 0, "slot": 3},
    "WIPRO": {"yahoo": "WIPRO.NS", "name": "WIPRO", "qty": 15, "avg": 160, "stop": 0, "slot": 4},
    "HCLTECH": {"yahoo": "HCLTECH.NS", "name": "HCLTECH", "qty": 6, "avg": 1202, "stop": 0, "slot": 5},
    "HEROMOTOCO": {"yahoo": "HEROMOTOCO.NS", "name": "HEROMOTOCO", "qty": 3, "avg": 5000, "stop": 0, "slot": 6},
    "AXISBANK": {"yahoo": "AXISBANK.NS", "name": "AXISBANK", "qty": 4, "avg": 1200, "stop": 0, "slot": 7},
    "NESTLEIND": {"yahoo": "NESTLEIND.NS", "name": "NESTLEIND", "qty": 2, "avg": 1290, "stop": 0, "slot": 8},
    "ICICIBANK": {"yahoo": "ICICIBANK.NS", "name": "ICICIBANK", "qty": 6, "avg": 1316, "stop": 0, "slot": 9},
    "ASIANPAINT": {"yahoo": "ASIANPAINT.NS", "name": "ASIANPAINT", "qty": 2, "avg": 2350, "stop": 0, "slot": 10},
    "BAJFINANCE": {"yahoo": "BAJFINANCE.NS", "name": "BAJFINANCE", "qty": 7, "avg": 975, "stop": 0, "slot": 11},
    "BHARTIARTL": {"yahoo": "BHARTIARTL.NS", "name": "BHARTIARTL", "qty": 2, "avg": 1762, "stop": 0, "slot": 12},
    "TCS": {"yahoo": "TCS.NS", "name": "TCS", "qty": 3, "avg": 2100, "stop": 0, "slot": 13},
    "SBIN": {"yahoo": "SBIN.NS", "name": "SBIN", "qty": 8, "avg": 958, "stop": 0, "slot": 14},
    "INFY": {"yahoo": "INFY.NS", "name": "INFY", "qty": 6, "avg": 1000, "stop": 0, "slot": 15},
}


# Rule constants
RULE1_GAIN_THRESHOLD_PCT = 50
LTCG_EXEMPTION_INR = 100000
HARVEST_MONTHS = {1, 2, 3}
