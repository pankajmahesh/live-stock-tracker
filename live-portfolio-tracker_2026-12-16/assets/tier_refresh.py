"""Tier refresh orchestration. Fetches, validates, writes data for a tier."""
import asyncio
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass

import yfinance as yf

from tier_config import Tier, TIER_CONFIG, TIER_1_DATA_SOURCES, get_symbols_for_tier
from async_rate_limiter import get_limiter, RateLimitConfig
from pipeline_state import get_state_manager, TierState
from data_validator import validate_stock_record, ValidationStatus
from google_finance_fetcher import fetch_google_finance
from pg_stocks import get_stocks_master
from pg_tier import update_stock_record as update_stocks_master, insert_data_quarantine, get_all_symbols

logger = logging.getLogger(__name__)


@dataclass
class FetchResult:
    """Result of fetching data for one stock."""
    symbol: str
    source: str
    data: Optional[Dict]
    error: Optional[str] = None


@dataclass
class CycleStats:
    """Statistics for a tier refresh cycle."""
    tier: str
    cycle_id: str
    total_symbols: int
    accepted: int
    accepted_single: int
    disputed: int
    rejected: int
    total_latency_seconds: float


class TierRefreshEngine:
    """Orchestrates refresh for a tier."""

    def __init__(self, tier: Tier):
        self.tier = tier
        self.config = TIER_CONFIG[tier]
        self.state_manager = get_state_manager()
        self.stats = None

    async def run_cycle(self, cycle_id: str) -> CycleStats:
        """Run a complete refresh cycle for this tier.

        Args:
            cycle_id: Unique cycle identifier (e.g., "cycle_2026_10_11_0900")

        Returns:
            CycleStats with summary of what was accepted/rejected
        """
        tier_name = self.config["name"]
        logger.info(f"Starting {tier_name} refresh cycle {cycle_id}")

        # Get symbols for this tier
        symbols = get_symbols_for_tier(self.tier)
        if not symbols:
            logger.warning(f"No symbols for tier {self.tier}")
            return CycleStats(
                tier=tier_name,
                cycle_id=cycle_id,
                total_symbols=0,
                accepted=0,
                accepted_single=0,
                disputed=0,
                rejected=0,
                total_latency_seconds=0.0,
            )

        # Initialize state (resume or create)
        state = self.state_manager.init_cycle(tier_name, cycle_id, symbols)
        pending = self.state_manager.get_pending_symbols(tier_name, symbols)

        logger.info(f"{tier_name}: {len(pending)} pending of {len(symbols)}")

        # Fetch all pending symbols
        start_time = datetime.utcnow()
        fetch_results = await self._fetch_batch(pending)

        # Validate and write
        known_symbols = set(get_all_symbols())
        stats = await self._validate_and_write(fetch_results, known_symbols, tier_name)

        # Update state
        for result in fetch_results:
            if result.error:
                self.state_manager.mark_failed(tier_name, result.symbol)
            else:
                self.state_manager.mark_completed(tier_name, result.symbol)

        self.state_manager.complete_cycle(tier_name)

        elapsed = (datetime.utcnow() - start_time).total_seconds()

        logger.info(
            f"{tier_name} cycle complete: "
            f"accepted={stats.accepted}, single={stats.accepted_single}, "
            f"disputed={stats.disputed}, rejected={stats.rejected}, "
            f"time={elapsed:.1f}s"
        )

        return stats

    async def _fetch_batch(self, symbols: List[str]) -> List[FetchResult]:
        """Fetch data for symbols using the tier's source chain.

        For Tier 1: Google Finance → yfinance → Google Sheets
        For others: yfinance batch → screener.in → Google Sheets
        """
        results = []

        if self.tier.value == "tier_1":
            # Tier 1: individual fetches with fallback
            tasks = [self._fetch_tier1(symbol) for symbol in symbols]
            results = await asyncio.gather(*tasks, return_exceptions=False)
        else:
            # Tier 2/3: batch yfinance
            results = await self._fetch_batch_yfinance(symbols)

        return results

    async def _fetch_tier1(self, symbol: str) -> FetchResult:
        """Fetch a single Tier 1 stock with fallback chain."""
        # 1. Try Google Finance
        data = await fetch_google_finance(symbol)
        if data:
            return FetchResult(symbol=symbol, source="google_finance", data=data)

        # 2. Try yfinance
        data = await self._fetch_yfinance(symbol)
        if data:
            return FetchResult(symbol=symbol, source="yfinance", data=data)

        # 3. Try Google Sheets (if available)
        # TODO: integrate google_sheets_nse

        # All sources failed
        return FetchResult(
            symbol=symbol,
            source="none",
            data=None,
            error="All sources exhausted"
        )

    async def _fetch_yfinance(self, symbol: str) -> Optional[Dict]:
        """Fetch from yfinance in async context."""
        limiter = get_limiter("yfinance", RateLimitConfig(5))
        await limiter.wait_if_needed()

        try:
            # Run yfinance in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            ticker = await loop.run_in_executor(None, lambda: yf.Ticker(symbol + ".NS"))
            info = await loop.run_in_executor(None, lambda: ticker.info)

            if not info:
                return None

            price = info.get("currentPrice") or info.get("regularMarketPrice")
            if not price or price <= 0:
                return None

            return {
                "price": float(price),
                "high_52w": info.get("fiftyTwoWeekHigh"),
                "low_52w": info.get("fiftyTwoWeekLow"),
                "day_change_pct": info.get("regularMarketChangePercent"),
                "previous_close": info.get("previousClose"),
            }
        except Exception as e:
            logger.debug(f"yfinance fetch failed for {symbol}: {e}")
            return None

    async def _fetch_batch_yfinance(self, symbols: List[str]) -> List[FetchResult]:
        """Fetch multiple symbols at once using yfinance batch."""
        limiter = get_limiter("yfinance", RateLimitConfig(5))
        await limiter.wait_if_needed()

        results = []

        try:
            loop = asyncio.get_event_loop()
            tickers_str = " ".join([f"{s}.NS" for s in symbols])

            # Batch download
            data = await loop.run_in_executor(
                None,
                lambda: yf.download(tickers_str, period="1d", progress=False)
            )

            if data is None or data.empty:
                return [
                    FetchResult(symbol=s, source="yfinance", data=None, error="No data")
                    for s in symbols
                ]

            # Parse results
            for symbol in symbols:
                try:
                    row = data.loc[:, symbol] if len(symbols) > 1 else data
                    price = float(row.get("Close", 0))

                    if price <= 0:
                        results.append(
                            FetchResult(symbol=symbol, source="yfinance", data=None, error="Invalid price")
                        )
                        continue

                    result_data = {"price": price}
                    if "High" in row:
                        result_data["high_52w"] = float(row["High"])
                    if "Low" in row:
                        result_data["low_52w"] = float(row["Low"])

                    results.append(FetchResult(symbol=symbol, source="yfinance", data=result_data))
                except Exception as e:
                    results.append(
                        FetchResult(symbol=symbol, source="yfinance", data=None, error=str(e))
                    )
        except Exception as e:
            logger.error(f"Batch yfinance fetch failed: {e}")
            results = [
                FetchResult(symbol=s, source="yfinance", data=None, error=str(e))
                for s in symbols
            ]

        return results

    async def _validate_and_write(
        self,
        fetch_results: List[FetchResult],
        known_symbols: set,
        tier_name: str
    ) -> CycleStats:
        """Validate fetched data and write to DB or quarantine."""
        stats = CycleStats(
            tier=tier_name,
            cycle_id="",
            total_symbols=len(fetch_results),
            accepted=0,
            accepted_single=0,
            disputed=0,
            rejected=0,
            total_latency_seconds=0.0,
        )

        for result in fetch_results:
            if result.error or not result.data:
                logger.warning(f"{result.symbol}: fetch failed ({result.error})")
                continue

            # Get last stored record for fallback
            last_stored = self._get_last_stored(result.symbol)

            # Validate
            validation = validate_stock_record(
                symbol=result.symbol,
                fetched_data=result.data,
                source=result.source,
                last_stored=last_stored,
                known_symbols=list(known_symbols)
            )

            # Write to DB or quarantine
            if validation.status == ValidationStatus.ACCEPTED:
                self._write_accepted(result.symbol, result.data, result.source, validation.status.value)
                stats.accepted += 1

            elif validation.status == ValidationStatus.ACCEPTED_SINGLE_SOURCE:
                self._write_accepted(result.symbol, result.data, result.source, validation.status.value)
                stats.accepted_single += 1

            elif validation.status == ValidationStatus.DISPUTED:
                self._write_quarantine(result.symbol, result.data, result.source, validation.reason)
                stats.disputed += 1

            elif validation.status == ValidationStatus.REJECTED:
                self._write_quarantine(result.symbol, result.data, result.source, validation.quarantine_reason)
                stats.rejected += 1

        return stats

    def _get_last_stored(self, symbol: str) -> Optional[Dict]:
        """Get last stored record for a symbol."""
        records = get_stocks_master(symbol=symbol)
        if records.get("ok") and records.get("stocks"):
            return records["stocks"][0]
        return None

    def _write_accepted(self, symbol: str, data: Dict, source: str, status: str) -> None:
        """Write an accepted record to stocks_master."""
        update_stocks_master(
            symbol=symbol,
            current_price=data.get("price"),
            day_change=data.get("day_change_pct"),
            high_52w=data.get("high_52w"),
            low_52w=data.get("low_52w"),
            source=source,
            validation_status=status
        )
        logger.info(f"{symbol}: accepted from {source}")

    def _write_quarantine(self, symbol: str, data: Dict, source: str, reason: str) -> None:
        """Write a rejected record to data_quarantine."""
        insert_data_quarantine(
            symbol=symbol,
            payload=data,
            source=source,
            reason=reason
        )
        logger.warning(f"{symbol}: quarantined from {source} ({reason})")


async def run_tier_refresh(tier: Tier, cycle_id: str) -> CycleStats:
    """Convenience function to run a tier refresh."""
    engine = TierRefreshEngine(tier)
    return await engine.run_cycle(cycle_id)
