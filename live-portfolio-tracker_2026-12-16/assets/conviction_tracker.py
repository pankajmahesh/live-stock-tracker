"""
Conviction Score Tracker - QUALITY-FIRST (PostgreSQL)
Monitors how conviction increases as Ollama enriches stock data.
Only high-quality NSE premium stocks earn conviction increases.
Prices come from the latest Google Sheet quote; fundamentals from stock_final; scores are written to ollama_conviction.
"""
import logging
from datetime import datetime

from pg import connect

logger = logging.getLogger(__name__)

# STRICT Quality thresholds (NSE premium stocks only)
MIN_MARKET_CAP_CR = 500  # Minimum ₹500 Cr
MIN_VOLUME = 500000  # Minimum daily volume
MAX_PLEDGE_RATIO = 0.10  # Max 10% pledge
MIN_ROE = 0.05  # Minimum 5% ROE
MAX_DE_RATIO = 2.5  # Max D/E ratio
MIN_PRICE = 20  # Minimum ₹20 per share


def is_quality_stock(symbol: str) -> bool:
    """Check if stock passes STRICT quality filters (reads PostgreSQL)."""
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT f.market_cap_cr, f.volume,
                       (SELECT p.pledged_pct / 100 FROM pledge_disclosures p WHERE p.security_id = s.id
                        ORDER BY p.as_of_date DESC LIMIT 1) AS pledge_ratio,
                       f.roe, f.debt_to_equity, q.price
                FROM securities s
                JOIN stock_final f ON f.security_id = s.id
                LEFT JOIN LATERAL (SELECT price FROM price_quotes pq WHERE pq.security_id = s.id
                                   AND pq.source = 'google_sheet' ORDER BY pq.quoted_at DESC LIMIT 1) q ON true
                WHERE s.symbol = %s
            """, (symbol,))
            row = cur.fetchone()

        if not row:
            return False

        market_cap, volume, pledge, roe, de, price = [None if v is None else float(v) for v in row]

        # Strict quality checks
        checks = [
            (market_cap and market_cap >= MIN_MARKET_CAP_CR, "Market Cap"),
            (volume and volume >= MIN_VOLUME, "Volume"),
            (pledge is None or pledge <= MAX_PLEDGE_RATIO, "Pledge"),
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
    """Update conviction score for a stock based on current data and QUALITY check (writes ollama_conviction)."""
    try:
        # Quality check FIRST
        quality = is_quality_stock(symbol)

        with connect() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT q.price, f.day_change_pct, r.high_52w, r.low_52w, f.volume, oc.conviction_score
                FROM securities s
                JOIN stock_final f ON f.security_id = s.id
                LEFT JOIN LATERAL (SELECT price FROM price_quotes pq WHERE pq.security_id = s.id
                                   AND pq.source = 'google_sheet' ORDER BY pq.quoted_at DESC LIMIT 1) q ON true
                LEFT JOIN price_ranges_52w r ON r.security_id = s.id
                LEFT JOIN ollama_conviction oc ON oc.security_id = s.id
                WHERE s.symbol = %s
            """, (symbol,))
            row = cur.fetchone()
            if not row:
                return {"status": "not_found"}

            price, day_change, high_52w, low_52w, volume, old_conviction = [None if v is None else float(v) for v in row]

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

            cur.execute("""
                INSERT INTO ollama_conviction (security_id, conviction_score, previous_score, quality_passed, updated_at)
                SELECT s.id, %s, %s, %s, now() FROM securities s WHERE s.symbol = %s
                ON CONFLICT (security_id) DO UPDATE SET
                    previous_score = ollama_conviction.conviction_score,
                    conviction_score = EXCLUDED.conviction_score,
                    quality_passed = EXCLUDED.quality_passed,
                    updated_at = now()
            """, (new_conviction, old_conviction, quality, symbol))
            conn.commit()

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
    """Get summary of conviction scores across all stocks that have an Ollama score (PostgreSQL)."""
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT
                    COUNT(*) AS total_stocks,
                    AVG(conviction_score) AS avg_conviction,
                    MAX(conviction_score) AS max_conviction,
                    MIN(conviction_score) AS min_conviction,
                    COUNT(*) FILTER (WHERE conviction_score > 70) AS high_conviction,
                    COUNT(*) FILTER (WHERE conviction_score BETWEEN 40 AND 70) AS medium_conviction,
                    COUNT(*) FILTER (WHERE conviction_score < 40) AS low_conviction
                FROM ollama_conviction
            """)
            stats = cur.fetchone()

        if stats and stats[0]:
            return {
                "total_stocks": stats[0] or 0,
                "avg_conviction": round(float(stats[1] or 0), 1),
                "max_conviction": round(float(stats[2] or 0), 1),
                "min_conviction": round(float(stats[3] or 0), 1),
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
    """Get top stocks by Ollama conviction score, before quality filtering (PostgreSQL)."""
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT s.symbol, q.price, f.day_change_pct, oc.conviction_score, oc.updated_at
                FROM ollama_conviction oc
                JOIN securities s ON s.id = oc.security_id
                LEFT JOIN stock_final f ON f.security_id = s.id
                LEFT JOIN LATERAL (SELECT price FROM price_quotes pq WHERE pq.security_id = s.id
                                   AND pq.source = 'google_sheet' ORDER BY pq.quoted_at DESC LIMIT 1) q ON true
                ORDER BY oc.conviction_score DESC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()

        return [{
            "symbol": r[0],
            "price": None if r[1] is None else float(r[1]),
            "day_change": None if r[2] is None else float(r[2]),
            "conviction": round(float(r[3]), 1),
            "updated_at": r[4].isoformat() if r[4] else None
        } for r in rows]

    except Exception as e:
        logger.error(f"Top conviction query failed: {e}")
        return []
