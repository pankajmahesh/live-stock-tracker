"""
Conviction Score Tracker - QUALITY-FIRST
Monitors how conviction increases as Ollama enriches stock data.
Only high-quality NSE premium stocks earn conviction increases.
"""
import logging
from datetime import datetime
from db_sqlite import get_db_connection

logger = logging.getLogger(__name__)

# STRICT Quality thresholds (NSE premium stocks only)
MIN_MARKET_CAP_CR = 500  # Minimum ₹500 Cr
MIN_VOLUME = 500000  # Minimum daily volume
MAX_PLEDGE_RATIO = 0.10  # Max 10% pledge
MIN_ROE = 0.05  # Minimum 5% ROE
MAX_DE_RATIO = 2.5  # Max D/E ratio
MIN_PRICE = 20  # Minimum ₹20 per share


def is_quality_stock(symbol: str) -> bool:
    """Check if stock passes STRICT quality filters."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT market_cap_cr, volume, pledge_ratio, roe, de_ratio, current_price
            FROM stocks_master WHERE symbol = ?
        """, (symbol,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return False

        market_cap, volume, pledge, roe, de, price = row

        # Strict quality checks
        checks = [
            (market_cap and market_cap >= MIN_MARKET_CAP_CR, "Market Cap"),
            (volume and volume >= MIN_VOLUME, "Volume"),
            (pledge and pledge <= MAX_PLEDGE_RATIO, "Pledge"),
            (roe and roe >= MIN_ROE, "ROE"),
            (de and de <= MAX_DE_RATIO, "D/E"),
            (price and price >= MIN_PRICE, "Price"),
        ]

        failed = [name for check, name in checks if not check]
        if failed:
            logger.debug(f"❌ {symbol} quality check failed: {', '.join(failed)}")
            return False

        logger.info(f"✅ {symbol} QUALITY VERIFIED")
        return True

    except Exception as e:
        logger.error(f"Quality check failed for {symbol}: {e}")
        return False


def calculate_conviction_score(
    price: float,
    day_change: float,
    high_52w: float,
    low_52w: float,
    volume: float,
    ollama_analysis: str = "",
    is_quality: bool = False
) -> float:
    """
    Calculate conviction score (0-100) based on QUALITY data ONLY.

    QUALITY REQUIREMENT:
    - Non-quality stocks stay at 50 (neutral, NO conviction gains)
    - Quality stocks earn conviction gains from Ollama + technical signals
    """
    # Non-quality stocks stay neutral
    if not is_quality:
        return 50

    conviction = 50  # Base score for quality stocks

    # Price momentum boost (±15 points, quality stocks only)
    if day_change > 2:
        conviction += min(10, day_change * 1.5)
    elif day_change < -1.5:
        conviction += max(-8, day_change * 1.5)

    # Price position in 52-week range (±12 points)
    if high_52w > 0 and low_52w > 0:
        price_position = (price - low_52w) / (high_52w - low_52w)
        if 0.6 < price_position < 0.85:
            conviction += 8  # Healthy middle zone
        elif price_position > 0.85:
            conviction += 5  # Near highs (verify strength)
        elif price_position < 0.15:
            conviction += 12  # Strong bounce opportunity

    # Volume validation (quality stocks only)
    if volume and volume >= MIN_VOLUME * 1.5:  # Elevated volume
        conviction += 8

    # Ollama AI analysis (±25 points, highest impact for quality)
    if ollama_analysis:
        analysis_upper = ollama_analysis.upper()
        if "BUY" in analysis_upper:
            conviction += 25  # Strong buy signal on quality stock
        elif "SELL" in analysis_upper:
            conviction -= 20  # Sell signal reduces conviction
        elif "HOLD" in analysis_upper:
            conviction += 0  # Neutral

    # Clamp to 50-95 (quality stocks never below 50)
    return max(50, min(95, conviction))


def update_stock_conviction(symbol: str, ollama_analysis: str = "") -> dict:
    """Update conviction score for a stock based on current data and QUALITY check."""
    try:
        # Quality check FIRST
        quality = is_quality_stock(symbol)

        conn = get_db_connection()
        cursor = conn.cursor()

        # Fetch current stock data
        cursor.execute("""
            SELECT current_price, day_change, high52w, low52w, volume, confidence_score
            FROM stocks_master WHERE symbol = ?
        """, (symbol,))

        row = cursor.fetchone()
        if not row:
            conn.close()
            return {"status": "not_found"}

        price, day_change, high_52w, low_52w, volume, old_conviction = row

        # Calculate new conviction (includes quality check)
        new_conviction = calculate_conviction_score(
            price or 0,
            day_change or 0,
            high_52w or 0,
            low_52w or 0,
            volume or 0,
            ollama_analysis,
            is_quality=quality
        )

        # Update database
        cursor.execute("""
            UPDATE stocks_master
            SET confidence_score = ?, updated_at = datetime('now')
            WHERE symbol = ?
        """, (new_conviction, symbol))

        conn.commit()
        conn.close()

        # Log improvement
        improvement = new_conviction - (old_conviction or 50)
        quality_tag = "🏆 PREMIUM" if quality else "⚠️ NON-QUALITY"

        if improvement > 5:
            logger.info(f"{quality_tag} {symbol}: Conviction ↑ {old_conviction or 50}% → {new_conviction}% (+{improvement}%)")
        elif improvement < -5:
            logger.info(f"{quality_tag} {symbol}: Conviction ↓ {old_conviction or 50}% → {new_conviction}% ({improvement}%)")

        return {
            "symbol": symbol,
            "quality": quality,
            "old_conviction": old_conviction or 50,
            "new_conviction": new_conviction,
            "improvement": improvement,
            "status": "updated"
        }

    except Exception as e:
        logger.error(f"Conviction update failed for {symbol}: {e}")
        return {"status": "error", "error": str(e)}


def get_conviction_summary() -> dict:
    """Get summary of conviction scores across all stocks."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Get conviction statistics
        cursor.execute("""
            SELECT
                COUNT(*) as total_stocks,
                AVG(confidence_score) as avg_conviction,
                MAX(confidence_score) as max_conviction,
                MIN(confidence_score) as min_conviction,
                COUNT(CASE WHEN confidence_score > 70 THEN 1 END) as high_conviction,
                COUNT(CASE WHEN confidence_score BETWEEN 40 AND 70 THEN 1 END) as medium_conviction,
                COUNT(CASE WHEN confidence_score < 40 THEN 1 END) as low_conviction
            FROM stocks_master
            WHERE source = 'google_sheets' AND confidence_score IS NOT NULL
        """)

        stats = cursor.fetchone()
        conn.close()

        if stats:
            return {
                "total_stocks": stats[0] or 0,
                "avg_conviction": round(stats[1] or 0, 1),
                "max_conviction": round(stats[2] or 0, 1),
                "min_conviction": round(stats[3] or 0, 1),
                "high_conviction_count": stats[4] or 0,
                "medium_conviction_count": stats[5] or 0,
                "low_conviction_count": stats[6] or 0,
                "timestamp": datetime.now().isoformat()
            }
        return {"status": "no_data"}

    except Exception as e:
        logger.error(f"Conviction summary failed: {e}")
        return {"status": "error", "error": str(e)}


def get_top_conviction_stocks(limit: int = 20) -> list:
    """Get top stocks by conviction score (before quality filtering)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT symbol, current_price, day_change, confidence_score, updated_at
            FROM stocks_master
            WHERE source = 'google_sheets' AND confidence_score IS NOT NULL
            ORDER BY confidence_score DESC
            LIMIT ?
        """, (limit,))

        stocks = []
        for row in cursor.fetchall():
            stocks.append({
                "symbol": row[0],
                "price": row[1],
                "day_change": row[2],
                "conviction": round(row[3], 1),
                "updated_at": row[4]
            })

        conn.close()
        return stocks

    except Exception as e:
        logger.error(f"Top conviction query failed: {e}")
        return []
