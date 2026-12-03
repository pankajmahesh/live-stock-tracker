"""Quick test of conviction engine"""
import sys
sys.path.insert(0, '.')
from ollama_conviction_engine import run_enrichment

# Test stocks
test_stocks = [
    {"symbol": "RELIANCE", "current_price": 1171, "day_change": -0.65, "high52w": 1500, "low52w": 800, "volume": 5000000, "market_cap_cr": 150000},
    {"symbol": "WIPRO", "current_price": 163, "day_change": 2.65, "high52w": 200, "low52w": 100, "volume": 3000000, "market_cap_cr": 80000},
    {"symbol": "SBIN", "current_price": 957, "day_change": 2.03, "high52w": 1200, "low52w": 600, "volume": 8000000, "market_cap_cr": 700000},
]

print("🧪 Testing Conviction Engine with 3 stocks...")
print("=" * 70)

results = run_enrichment(test_stocks)

print("\nResults:")
for result in results:
    print(f"\n{result['symbol']}:")
    print(f"  Conviction: {result['conviction']:.0f}%")
    print(f"  Trend: {result['trend']}")
    print(f"  Verdict: {result['verdict']}")
    print(f"  Quality Score: {result['quality_score']:.0f}%")
    print(f"  Reasoning: {result['reasoning']}")
    print(f"  Status: {result['status']}")
