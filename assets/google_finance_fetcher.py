"""Google Finance price fetcher. Primary source for Tier 1 stocks."""
import asyncio
import re
from typing import Dict, Optional
from datetime import datetime
import aiohttp
from async_rate_limiter import get_limiter, RateLimitConfig


class GoogleFinanceFetcher:
    """Fetches live prices from Google Finance."""

    # Browser-like user agent to avoid blocking
    USER_AGENT = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    TIMEOUT_SECONDS = 5
    MAX_RETRIES = 2

    def __init__(self):
        """Initialize fetcher."""
        self.limiter = get_limiter("google_finance", RateLimitConfig(60))

    async def fetch_price(self, symbol: str) -> Optional[Dict[str, any]]:
        """Fetch price data for a symbol from Google Finance.

        Args:
            symbol: NSE symbol (e.g., "RELIANCE")

        Returns:
            Dict with keys: price, high_52w, low_52w, day_change_pct, previous_close, timestamp
            Or None if fetch fails
        """
        await self.limiter.wait_if_needed()

        url = f"https://www.google.com/finance/quote/{symbol}:NSE"

        for attempt in range(self.MAX_RETRIES):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        url,
                        headers={"User-Agent": self.USER_AGENT},
                        timeout=aiohttp.ClientTimeout(total=self.TIMEOUT_SECONDS),
                    ) as resp:
                        if resp.status != 200:
                            continue

                        html = await resp.text()
                        parsed = self._parse_price_data(html, symbol)

                        if parsed:
                            parsed["timestamp"] = datetime.utcnow().isoformat() + "Z"
                            parsed["source"] = "google_finance"
                            return parsed

            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                if attempt < self.MAX_RETRIES - 1:
                    await asyncio.sleep(1.0 * (2 ** attempt))
                    continue
                # On last attempt, return None
                return None

        return None

    @staticmethod
    def _parse_price_data(html: str, symbol: str) -> Optional[Dict[str, any]]:
        """Parse price data from HTML. Returns None if parse fails.

        This is fragile by design since we're scraping. Any parse failure
        causes fallback to the next source without junk data reaching the DB.
        """
        try:
            # Look for the main price data in script tags
            # Google Finance embeds data in JSON within script elements

            # Pattern 1: Look for price in data-* attributes or common selectors
            # Price is typically in a data structure or visible text
            price_pattern = r'"lastPrice"\s*:\s*(\d+\.?\d*)'
            price_match = re.search(price_pattern, html)

            if not price_match:
                # Fallback: look for common price patterns
                price_pattern = r'>([0-9,]+\.?\d*)</span>'
                price_match = re.search(price_pattern, html)

            if not price_match:
                return None

            try:
                price = float(price_match.group(1).replace(",", ""))
            except (ValueError, AttributeError):
                return None

            if price <= 0:
                return None

            # 52-week high/low patterns
            high_52w = None
            low_52w = None

            high_pattern = r'52.?week high[^0-9]*[\$₹]?\s*([0-9,]+\.?\d*)'
            high_match = re.search(high_pattern, html, re.IGNORECASE)
            if high_match:
                try:
                    high_52w = float(high_match.group(1).replace(",", ""))
                except ValueError:
                    pass

            low_pattern = r'52.?week low[^0-9]*[\$₹]?\s*([0-9,]+\.?\d*)'
            low_match = re.search(low_pattern, html, re.IGNORECASE)
            if low_match:
                try:
                    low_52w = float(low_match.group(1).replace(",", ""))
                except ValueError:
                    pass

            # Day change percentage
            day_change_pct = None
            change_pattern = r'([-+]?\d+\.?\d*)\s*%'
            change_match = re.search(change_pattern, html)
            if change_match:
                try:
                    day_change_pct = float(change_match.group(1))
                except ValueError:
                    pass

            # Construct result
            result = {
                "price": price,
                "high_52w": high_52w,
                "low_52w": low_52w,
                "day_change_pct": day_change_pct,
            }

            # Only include fields that are actually populated
            return {k: v for k, v in result.items() if v is not None}

        except Exception:
            # Any parsing error returns None (safe fallback)
            return None


async def fetch_google_finance(symbol: str) -> Optional[Dict]:
    """Convenience function to fetch from Google Finance."""
    fetcher = GoogleFinanceFetcher()
    return await fetcher.fetch_price(symbol)
