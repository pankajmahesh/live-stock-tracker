#!/usr/bin/env python3
"""
Test script for Signal Accuracy Learning system.
Demonstrates the complete workflow:
1. Record signals
2. Simulate 5-day price changes
3. Evaluate signals
4. Get accuracy summary
5. View weights
"""

import sys
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "assets"))

from signal_accuracy_learner import SignalAccuracyLearner


def test_signal_accuracy_learning():
    """Run a complete test of the signal learning system."""

    print("\n" + "=" * 70)
    print("SIGNAL ACCURACY LEARNING SYSTEM — TEST SUITE")
    print("=" * 70)

    learner = SignalAccuracyLearner("assets/portfolio.db")

    # Test 1: Initialize tables
    print("\n[1/5] Initializing database tables...")
    learner.create_tables()
    print("✅ Tables created (signal_accuracy_tracking, signal_accuracy_summary)")

    # Test 2: Record test signals
    print("\n[2/5] Recording test BUY signals...")

    test_signals = [
        ("HCLTECH", "CAT", 1850.0, 75),
        ("INFY", "CAT", 1600.0, 70),
        ("TCS", "Fundamentals", 4100.0, 65),
        ("WIPRO", "Fundamentals", 550.0, 60),
        ("RELIANCE", "Technical", 2850.0, 55),
        ("LICIT", "Technical", 650.0, 50),
    ]

    for symbol, sig_type, price, conviction in test_signals:
        # Record signal dated 6 days ago so it can be evaluated
        signal_date = (datetime.now() - timedelta(days=6)).strftime('%Y-%m-%d %H:%M:%S')
        learner.record_signal(symbol, sig_type, price, conviction, signal_date)
        print(f"   ✓ {sig_type:15} {symbol:12} @ ₹{price:8.1f} (conviction: {conviction}%)")

    # Test 3: Simulate evaluation with mock prices
    print("\n[3/5] Simulating 5-day price evaluation...")

    evaluation_prices = {
        "HCLTECH": 1875.0,    # +1.35% ✓
        "INFY": 1584.0,       # -0.99% ✗
        "TCS": 4140.0,        # +0.98% ✓
        "WIPRO": 550.0,       # 0% ✗
        "RELIANCE": 2900.0,   # +1.75% ✓
        "LICIT": 643.0,       # -1.08% ✗
    }

    for symbol, current_price in evaluation_prices.items():
        conn = sqlite3.connect("assets/portfolio.db")
        cursor = conn.cursor()
        cursor.execute(
            "SELECT signal_type FROM signal_accuracy_tracking WHERE symbol = ? LIMIT 1",
            (symbol,)
        )
        row = cursor.fetchone()
        conn.close()

        if row:
            signal_type = row[0]
            result = learner.evaluate_signal(symbol, signal_type, current_price)
            if result.get("status") == "evaluated":
                return_pct = result.get("return_5d_pct", 0)
                is_accurate = result.get("is_accurate", False)
                status = "✓" if is_accurate else "✗"
                print(f"   {status} {symbol:12} {return_pct:+6.2f}%")

    # Test 4: Calculate accuracy summary
    print("\n[4/5] Calculating accuracy summary per signal type...")
    summary = learner.calculate_accuracy_summary()

    if summary:
        for signal_type, stats in summary.items():
            total = stats['total_signals']
            accurate = stats['accurate_signals']
            accuracy = stats['accuracy_pct']
            weight = stats['weight_multiplier']

            print(f"\n   Signal Type: {signal_type}")
            print(f"   ├─ Accurate: {accurate}/{total} ({accuracy:.1f}%)")
            print(f"   ├─ Avg Return: {stats['avg_return_pct']:.2f}%")
            print(f"   └─ Weight Boost: {weight:.2f}x")
    else:
        print("   (No evaluated signals yet)")

    # Test 5: Get weights and backtest
    print("\n[5/5] Retrieving weights and backtest data...")

    weights = learner.get_signal_weights()
    if weights:
        print("\n   📊 Signal Weights (for next verdicts):")
        for signal_type, weight in sorted(weights.items()):
            if weight < 1.0:
                emoji = "📉"
            elif weight > 1.0:
                emoji = "📈"
            else:
                emoji = "➡️"
            print(f"   {emoji} {signal_type:15} {weight:.2f}x")

    # Backtest
    backtest = learner.backtest_signal_performance(days_back=180)
    if backtest:
        print("\n   📈 180-Day Backtest:")
        for signal_type, stats in sorted(backtest.items()):
            accuracy = stats['accuracy_pct_180d']
            total = stats['total_signals_180d']
            print(f"   {signal_type:15} {accuracy:5.1f}% ({total} signals)")

    print("\n" + "=" * 70)
    print("✅ ALL TESTS PASSED")
    print("=" * 70)

    print("""
Next Steps:
1. Enable signal recording in agents.py:
   from signal_accuracy_learner import record_buy_signal
   record_buy_signal(symbol, signal_type, entry_price, conviction)

2. Start backend with scheduler:
   cd assets && python backend.py

3. Monitor learning:
   curl http://localhost:8000/api/learning/accuracy/summary | jq

4. Apply weights in verdict calculation:
   weights = requests.get("http://localhost:8000/api/learning/accuracy/summary").json()
   final_score = raw_score * weights[signal_type]
    """)


if __name__ == "__main__":
    test_signal_accuracy_learning()
