"""Tier 3 refresh orchestration. Daily bulk refresh for 827 stocks, validate, write."""
import asyncio
import logging
from typing import Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass

import yfinance as yf

from tier_config import Tier, TIER_CONFIG, TIER_3_DATA_SOURCES, get_symbols_for_tier
from async_rate_limiter import get_limiter, RateLimitConfig
from pipeline_state import get_state_manager
from data_validator import validate_stock_record, ValidationStatus
from db_sqlite import (
    get_stocks_master,
    update_stocks_master,
    insert_data_quarantine,
    get_all_symbols,
)
from screener_api import ScreenerAPI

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


class Tier3RefreshEngine:
    """Orchestrates refresh for Tier 3 (827 stocks, bulk daily optimized)."""

    def __init__(self):
        self.tier = Tier.TIER_3
        self.config = TIER_CONFIG[self.tier]
        self.state_manager = get_state_manager()
        self.screener = ScreenerAPI()

    async def run_cycle(self, cycle_id: str) -> CycleStats:
        """Run a complete refresh cycle for Tier 3.

        Args:
            cycle_id: Unique cycle identifier (e.g., "cycle_2026_10_11_1700")

        Returns:
            CycleStats with summary of what was accepted/rejected
        """
        tier_name = self.config["name"]
        logger.info(f"Starting {tier_name} refresh cycle {cycle_id}")

        # Get symbols for Tier 3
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

        # Fetch all pending symbols (batched for efficiency)
        start_time = datetime.utcnow()
        fetch_results = await self._fetch_batch_optimized(pending)

        # Validate and write (validation gate enforced)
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

    async def _fetch_batch_optimized(self, symbols: List[str]) -> List[FetchResult]:
        """Fetch Tier 3 symbols in batches: yfinance first, screener.in fallback.

        Batch size: 50 stocks per batch (larger than Tier 2 since daily frequency).
        """
        batch_size = 50
        batches = [symbols[i:i + batch_size] for i in range(0, len(symbols), batch_size)]

        all_results = []

        # Fetch from yfinance in batches
        yf_results = []
        for batch in batches:
            batch_results = await self._fetch_batch_yfinance(batch)
            yf_results.extend(batch_results)
            logger.info(f"Tier 3 batch processed: {len(batch)} stocks")

        # For failed yfinance fetches, try screener.in (parallel for speed)
        failed_symbols = [r.symbol for r in yf_results if r.error or not r.data]
        if failed_symbols:
            logger.info(f"Attempting fallback for {len(failed_symbols)} failed fetches")
            screener_results = await self._fetch_batch_screener(failed_symbols)
            # Replace failed results with screener results
            for screener_result in screener_results:
                for i, yf_result in enumerate(yf_results):
                    if yf_result.symbol == screener_result.symbol and yf_result.error:
                        yf_results[i] = screener_result
                        break

        all_results = yf_results

        return all_results

    async def _fetch_batch_yfinance(self, symbols: List[str]) -> List[FetchResult]:
        """Fetch symbols from yfinance in one batch."""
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
                    if len(symbols) == 1:
                        row = data
                    else:
                        row = data.loc[:, symbol] if symbol in data.columns else None

                    if row is None:
                        results.append(
                            FetchResult(symbol=symbol, source="yfinance", data=None, error="Symbol not in data")
                        )
                        continue

                    price = float(row.get("Close", 0)) if isinstance(row, dict) else float(row["Close"])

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

    async def _fetch_batch_screener(self, symbols: List[str]) -> List[FetchResult]:
        """Fetch symbols from screener.in as fallback."""
        limiter = get_limiter("screener_in", RateLimitConfig(50))
        results = []

        for symbol in symbols:
            try:
                await limiter.wait_if_needed()

                loop = asyncio.get_event_loop()
                company = await loop.run_in_executor(
                    None,
                    lambda s=symbol: self.screener.get_company(s)
                )

                if not company:
                    results.append(
                        FetchResult(symbol=symbol, source="screener_in", data=None, error="Company not found")
                    )
                    continue

                # Extract price from screener data
                price = company.get("current_price") or company.get("price")
                if not price or price <= 0:
                    results.append(
                        FetchResult(symbol=symbol, source="screener_in", data=None, error="No valid price")
                    )
                    continue

                result_data = {
                    "price": float(price),
                    "high_52w": company.get("high_52w"),
                    "low_52w": company.get("low_52w"),
                }

                results.append(FetchResult(symbol=symbol, source="screener_in", data=result_data))
            except Exception as e:
                logger.debug(f"screener.in fetch failed for {symbol}: {e}")
                results.append(
                    FetchResult(symbol=symbol, source="screener_in", data=None, error=str(e))
                )

        return results

    async def _validate_and_write(
        self,
        fetch_results: List[FetchResult],
        known_symbols: set,
        tier_name: str
    ) -> CycleStats:
        """Validate fetched data and write to DB or quarantine (validation gate)."""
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

            # Validate: no data reaches DB without passing validation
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
        """Write a rejected record to data_quarantine (validation gate holds firm)."""
        insert_data_quarantine(
            symbol=symbol,
            payload=data,
            source=source,
            reason=reason
        )
        logger.warning(f"{symbol}: quarantined from {source} ({reason})")


async def run_tier3_refresh(cycle_id: str) -> CycleStats:
    """Convenience function to run a Tier 3 refresh."""
    engine = Tier3RefreshEngine()
    return await engine.run_cycle(cycle_id)
