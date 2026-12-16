"""Agent 6: Real Earnings Fetcher. Fetches quarterly earnings data with validation."""
import asyncio
import logging
from typing import Dict, Optional
from datetime import datetime, timedelta
import yfinance as yf

from async_rate_limiter import get_limiter, RateLimitConfig
from tier_config import CORE_15
from screener_api import ScreenerAPI
from pg import connect as pg_connect

logger = logging.getLogger(__name__)


class EarningsValidator:
    """Validates quarterly earnings data before DB write."""

    @staticmethod
    def validate(symbol: str, earnings_data: Dict) -> tuple[bool, Optional[str]]:
        """Validate earnings record.

        Returns: (is_valid, error_reason)
        """
        if not earnings_data:
            return False, "No earnings data"

        # Revenue must be positive
        revenue = earnings_data.get("revenue")
        if not revenue or revenue <= 0:
            return False, f"Invalid revenue: {revenue}"

        # Profit can be negative (losses are valid)
        profit = earnings_data.get("profit")
        if profit is None or not isinstance(profit, (int, float)):
            return False, f"Invalid profit: {profit}"

        # Quarter date must be plausible
        quarter_end = earnings_data.get("quarter_end")
        if not quarter_end:
            return False, "Missing quarter_end date"

        try:
            q_date = datetime.fromisoformat(quarter_end.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            return False, f"Invalid quarter_end format: {quarter_end}"

        # Quarter cannot be in the future
        if q_date > datetime.utcnow():
            return False, f"Quarter date {quarter_end} is in the future"

        # Quarter must be recent (within last 2 years)
        if q_date < datetime.utcnow() - timedelta(days=730):
            return False, f"Quarter date {quarter_end} is too old"

        return True, None


class RealEarningsFetcher:
    """Fetches real earnings data from screener.in and yfinance."""

    def __init__(self):
        self.screener = ScreenerAPI()
        self.limiter = get_limiter("earnings_fetch", RateLimitConfig(50))

    async def fetch_earnings(self, symbol: str) -> Optional[Dict]:
        """Fetch latest quarterly earnings for a symbol.

        Returns dict with: revenue, profit, quarter_end, earnings_per_share, margin
        """
        await self.limiter.wait_if_needed()

        # Try screener.in first
        data = await self._fetch_screener(symbol)
        if data:
            return data

        # Fallback to yfinance
        data = await self._fetch_yfinance(symbol)
        if data:
            return data

        return None

    async def _fetch_screener(self, symbol: str) -> Optional[Dict]:
        """Fetch from screener.in API."""
        try:
            loop = asyncio.get_event_loop()
            company = await loop.run_in_executor(
                None,
                lambda: self.screener.get_company(symbol)
            )

            if not company:
                return None

            # Extract latest quarter financials
            financials = company.get("financials", {})
            if not financials:
                return None

            latest = financials[0] if isinstance(financials, list) else financials

            return {
                "symbol": symbol,
                "revenue": float(latest.get("revenue", 0)) if latest.get("revenue") else None,
                "profit": float(latest.get("profit", 0)) if latest.get("profit") else None,
                "quarter_end": latest.get("quarter_end"),
                "earnings_per_share": float(latest.get("eps", 0)) if latest.get("eps") else None,
                "margin": float(latest.get("margin", 0)) if latest.get("margin") else None,
                "source": "screener_in",
                "fetched_at": datetime.utcnow().isoformat() + "Z",
            }
        except Exception as e:
            logger.debug(f"Screener.in fetch failed for {symbol}: {e}")
            return None

    async def _fetch_yfinance(self, symbol: str) -> Optional[Dict]:
        """Fetch from yfinance as fallback."""
        try:
            loop = asyncio.get_event_loop()
            ticker = await loop.run_in_executor(
                None,
                lambda: yf.Ticker(symbol + ".NS")
            )

            # Try to get quarterly financials
            quarterly_financials = await loop.run_in_executor(
                None,
                lambda: ticker.quarterly_financials
            )

            if quarterly_financials is None or quarterly_financials.empty:
                return None

            # Get latest quarter
            latest_quarter = quarterly_financials.iloc[:, 0]

            revenue = latest_quarter.get("Total Revenue")
            net_income = latest_quarter.get("Net Income")

            if not revenue:
                return None

            return {
                "symbol": symbol,
                "revenue": float(revenue),
                "profit": float(net_income) if net_income else None,
                "quarter_end": str(quarterly_financials.columns[0].date()),
                "source": "yfinance",
                "fetched_at": datetime.utcnow().isoformat() + "Z",
            }
        except Exception as e:
            logger.debug(f"yfinance fetch failed for {symbol}: {e}")
            return None


async def fetch_and_store_earnings(symbol: str) -> Dict:
    """Fetch earnings for a symbol and store in DB if valid.

    Returns: {ok: bool, data: dict, error: str}
    """
    fetcher = RealEarningsFetcher()
    validator = EarningsValidator()

    # Fetch
    earnings_data = await fetcher.fetch_earnings(symbol)
    if not earnings_data:
        return {
            "ok": False,
            "symbol": symbol,
            "error": "All earnings sources exhausted"
        }

    # Validate
    is_valid, error = validator.validate(symbol, earnings_data)
    if not is_valid:
        logger.warning(f"{symbol}: earnings validation failed: {error}")
        return {
            "ok": False,
            "symbol": symbol,
            "error": error
        }

    # Store in DB
    try:
        with pg_connect() as conn, conn.cursor() as cursor:
            cursor.execute(
                """INSERT INTO earnings_data
                   (security_id, quarter_end, revenue, profit, earnings_per_share, margin, source, fetched_at)
                   SELECT s.id, %s, %s, %s, %s, %s, %s, COALESCE(%s::timestamptz, now())
                   FROM securities s WHERE s.symbol = %s
                   ON CONFLICT (security_id, quarter_end) DO UPDATE SET
                       revenue = EXCLUDED.revenue, profit = EXCLUDED.profit,
                       earnings_per_share = EXCLUDED.earnings_per_share, margin = EXCLUDED.margin,
                       source = EXCLUDED.source, fetched_at = EXCLUDED.fetched_at""",
                (
                    earnings_data.get("quarter_end"),
                    earnings_data.get("revenue"),
                    earnings_data.get("profit"),
                    earnings_data.get("earnings_per_share"),
                    earnings_data.get("margin"),
                    earnings_data.get("source"),
                    earnings_data.get("fetched_at"),
                    symbol,
                )
            )
            conn.commit()

        logger.info(f"{symbol}: earnings stored from {earnings_data.get('source')}")

        return {
            "ok": True,
            "symbol": symbol,
            "data": earnings_data
        }
    except Exception as e:
        logger.error(f"{symbol}: failed to store earnings: {e}")
        return {
            "ok": False,
            "symbol": symbol,
            "error": f"DB store failed: {e}"
        }


async def fetch_earnings_batch(symbols: list) -> list:
    """Fetch earnings for multiple symbols in parallel."""
    tasks = [fetch_and_store_earnings(symbol) for symbol in symbols]
    return await asyncio.gather(*tasks)


# For Tier 1 daily job
async def scheduled_earnings_refresh_tier1():
    """Fetch earnings for Tier 1 stocks daily at 8:30 AM."""
    logger.info(f"Starting Tier 1 earnings refresh for {len(CORE_15)} stocks")

    results = await fetch_earnings_batch(CORE_15)

    successful = sum(1 for r in results if r["ok"])
    failed = sum(1 for r in results if not r["ok"])

    logger.info(f"Earnings refresh complete: {successful} successful, {failed} failed")

    return {
        "status": "complete",
        "successful": successful,
        "failed": failed,
        "total": len(CORE_15)
    }
