"""
Updated test fixtures with current Top 15 portfolio stocks
Generated: Oct 5, 2026
"""

# Top 15 live portfolio stocks (as of Oct 5, 2026)
LIVE_PORTFOLIO = {
    'SBIN': {
        'symbol': 'SBIN',
        'conviction': 100.0,
        'pe': 10.0,
        'eps': 93.0,
        'marketcap': 884154.6,
        'price': 958.0,
        'high52w': 1235.0,
        'low52w': 857.0,
        'volatility': 2.0,
        'shares': 8
    },
    'HCLTECH': {
        'symbol': 'HCLTECH',
        'conviction': 100.0,
        'pe': 19.0,
        'eps': 64.0,
        'marketcap': 325152.0,
        'price': 1202.0,
        'high52w': 1780.0,
        'low52w': 1030.0,
        'volatility': 2.5,
        'shares': 6
    },
    'HDFCAMC': {
        'symbol': 'HDFCAMC',
        'conviction': 100.0,
        'pe': 34.0,
        'eps': 69.0,
        'marketcap': 50037.0,
        'price': 2339.0,
        'high52w': 2950.0,
        'low52w': 1850.0,
        'volatility': 2.2,
        'shares': 3
    },
    'ICICIBANK': {
        'symbol': 'ICICIBANK',
        'conviction': 100.0,
        'pe': 17.0,
        'eps': 77.0,
        'marketcap': 944292.3,
        'price': 1316.0,
        'high52w': 1605.0,
        'low52w': 1042.0,
        'volatility': 2.3,
        'shares': 6
    },
    'M&M': {
        'symbol': 'M&M',
        'conviction': 76.7,
        'pe': 17.0,
        'eps': 164.0,
        'marketcap': 341820.0,
        'price': 2851.0,
        'high52w': 3250.0,
        'low52w': 2100.0,
        'volatility': 2.8,
        'shares': 2
    },
    'WAAREEENER': {
        'symbol': 'WAAREEENER',
        'conviction': 68.0,
        'pe': 18.0,
        'eps': 133.0,
        'marketcap': 66991.0,
        'price': 2329.0,
        'high52w': 2800.0,
        'low52w': 1650.0,
        'volatility': 3.2,
        'shares': 2
    },
    'MAZDOCK': {
        'symbol': 'MAZDOCK',
        'conviction': 78.2,
        'pe': 31.0,
        'eps': 66.0,
        'marketcap': 83195.0,
        'price': 2063.0,
        'high52w': 2400.0,
        'low52w': 1500.0,
        'volatility': 2.6,
        'shares': 3
    },
    'EICHERMOT': {
        'symbol': 'EICHERMOT',
        'conviction': 78.2,
        'pe': 33.0,
        'eps': 210.0,
        'marketcap': 191901.0,
        'price': 6991.0,
        'high52w': 7800.0,
        'low52w': 4500.0,
        'volatility': 3.0,
        'shares': 0
    },
    'RELIANCE': {
        'symbol': 'RELIANCE',
        'conviction': 63.9,
        'pe': 20.0,
        'eps': 89.0,
        'marketcap': 1554000.0,
        'price': 1177.0,
        'high52w': 1612.0,
        'low52w': 1000.0,
        'volatility': 2.1,
        'shares': 4
    },
    'PERSISTENT': {
        'symbol': 'PERSISTENT',
        'conviction': 100.0,
        'pe': 45.0,
        'eps': 122.0,
        'marketcap': 86297.5,
        'price': 5506.0,
        'high52w': 6599.0,
        'low52w': 4245.0,
        'volatility': 2.7,
        'shares': 1
    },
    'BAJAJ-AUTO': {
        'symbol': 'BAJAJ-AUTO',
        'conviction': 65.1,
        'pe': 22.0,
        'eps': 453.0,
        'marketcap': 328000.0,
        'price': 9988.0,
        'high52w': 12470.0,
        'low52w': 8605.0,
        'volatility': 2.9,
        'shares': 0
    },
    'BAJFINANCE': {
        'symbol': 'BAJFINANCE',
        'conviction': 85.28,
        'pe': 30.0,
        'eps': 33.0,
        'marketcap': 60545.4,
        'price': 975.0,
        'high52w': 1176.0,
        'low52w': 787.0,
        'volatility': 2.4,
        'shares': 7
    },
    'HAL': {
        'symbol': 'HAL',
        'conviction': 78.65,
        'pe': 33.0,
        'eps': 139.0,
        'marketcap': 310271.2,
        'price': 4639.0,
        'high52w': 5800.0,
        'low52w': 3200.0,
        'volatility': 2.8,
        'shares': 1
    },
    'CHOLAFIN': {
        'symbol': 'CHOLAFIN',
        'conviction': 65.18,
        'pe': 24.0,
        'eps': 68.0,
        'marketcap': 136961.0,
        'price': 1603.0,
        'high52w': 1953.0,
        'low52w': 1299.0,
        'volatility': 2.3,
        'shares': 3
    },
    'BHARTIARTL': {
        'symbol': 'BHARTIARTL',
        'conviction': 64.0,
        'pe': 28.0,
        'eps': 63.0,
        'marketcap': 563000.0,
        'price': 1763.0,
        'high52w': 2100.0,
        'low52w': 1400.0,
        'volatility': 2.5,
        'shares': 2
    }
}

# Test cases using current portfolio
TEST_CASES = {
    'high_conviction': ['SBIN', 'HCLTECH', 'HDFCAMC', 'ICICIBANK', 'PERSISTENT'],
    'mid_conviction': ['BAJFINANCE', 'HAL', 'MAZDOCK', 'EICHERMOT'],
    'lower_conviction': ['M&M', 'WAAREEENER', 'RELIANCE', 'CHOLAFIN', 'BHARTIARTL'],
}

print(f"✅ Test fixtures updated with {len(LIVE_PORTFOLIO)} live portfolio stocks")
