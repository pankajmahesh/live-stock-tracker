"""Data validation gate. Ensures no junk data reaches the database."""
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass
from enum import Enum
import math


class ValidationStatus(Enum):
    """Validation outcome."""
    ACCEPTED = "accepted"
    ACCEPTED_SINGLE_SOURCE = "accepted_single_source"
    DISPUTED = "disputed"
    REJECTED = "rejected"


@dataclass
class ValidationResult:
    """Result of validating a price record."""
    status: ValidationStatus
    reason: Optional[str] = None
    quarantine_reason: Optional[str] = None  # If rejected, why
    last_good_value: Optional[Dict[str, Any]] = None  # Fall back to this
    source: Optional[str] = None


class PriceValidator:
    """Validates stock price records before DB write."""

    # Price tolerance: detect paise/rupee confusion or splits
    PRICE_UNIT_MIN_RATIO = 0.2  # New price should be >= 20% of last known
    PRICE_UNIT_MAX_RATIO = 5.0  # New price should be <= 500% of last known

    # Day change sanity: catch data errors
    DAY_CHANGE_MAX_PCT = 20.0  # Alert on jumps > 20% vs last close

    # Cross-source agreement
    CROSS_SOURCE_TOLERANCE_PCT = 2.0  # Sources should agree within 2%

    def __init__(self, known_symbols: Optional[List[str]] = None):
        """
        Args:
            known_symbols: List of valid NSE symbols. If None, any symbol accepted.
        """
        self.known_symbols = set(known_symbols) if known_symbols else None

    def validate(
        self,
        symbol: str,
        price: Optional[float],
        timestamp: Optional[str],
        source: str,
        last_stored_record: Optional[Dict[str, Any]] = None,
        high_52w: Optional[float] = None,
        low_52w: Optional[float] = None,
        day_change_pct: Optional[float] = None,
        previous_close: Optional[float] = None,
        additional_data: Optional[Dict[str, Any]] = None,
        cross_source_price: Optional[float] = None,  # Price from another source
    ) -> ValidationResult:
        """Validate a price record.

        Args:
            symbol: Stock symbol (e.g., "RELIANCE")
            price: Current price in rupees
            timestamp: ISO timestamp of fetch
            source: Data source (e.g., "google_finance", "yfinance")
            last_stored_record: Previous DB record for this symbol
            high_52w: 52-week high
            low_52w: 52-week low
            day_change_pct: Day change percentage
            previous_close: Previous day close
            additional_data: Extra fields to store
            cross_source_price: Price from a different source for comparison

        Returns:
            ValidationResult with status and reason
        """
        # 1. Symbol validation
        if not symbol or not isinstance(symbol, str):
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason="Invalid symbol: not a string or empty"
            )

        if self.known_symbols and symbol not in self.known_symbols:
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason=f"Symbol {symbol} not in known universe"
            )

        # 2. Price validation
        if price is None or not isinstance(price, (int, float)):
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason="Price is None or not a number"
            )

        if math.isnan(price) or math.isinf(price):
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason="Price is NaN or infinity"
            )

        if price <= 0:
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason=f"Price {price} is not positive"
            )

        # 3. Timestamp validation
        if not timestamp:
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason="Timestamp is missing"
            )

        try:
            fetch_time = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason=f"Timestamp {timestamp} is invalid ISO format"
            )

        # Check if timestamp is not too old (more than 24 hours)
        now = datetime.utcnow().replace(tzinfo=fetch_time.tzinfo) if fetch_time.tzinfo else datetime.utcnow()
        age_hours = (now - fetch_time).total_seconds() / 3600
        if age_hours > 24:
            return ValidationResult(
                ValidationStatus.REJECTED,
                quarantine_reason=f"Timestamp is {age_hours:.1f} hours old (stale)"
            )

        # 4. Range validation (52w high/low)
        issues = []
        if high_52w is not None and low_52w is not None:
            if not (isinstance(high_52w, (int, float)) and isinstance(low_52w, (int, float))):
                issues.append("52w high/low not numbers")
            elif math.isnan(high_52w) or math.isnan(low_52w):
                issues.append("52w high/low contain NaN")
            elif high_52w < low_52w:
                issues.append(f"52w high {high_52w} < low {low_52w}")
            elif not (low_52w <= price <= high_52w):
                # Allow small tolerance
                tolerance = (high_52w - low_52w) * 0.02
                if not (low_52w - tolerance <= price <= high_52w + tolerance):
                    issues.append(f"Price {price} outside 52w range [{low_52w}, {high_52w}]")

        # 5. Unit sanity check (catch paise vs rupee)
        if last_stored_record:
            last_price = last_stored_record.get("current_price")
            if last_price and last_price > 0:
                ratio = price / last_price
                if ratio < self.PRICE_UNIT_MIN_RATIO or ratio > self.PRICE_UNIT_MAX_RATIO:
                    issues.append(
                        f"Price jumped {ratio:.1f}x from {last_price} to {price} "
                        "(possible paise/rupee confusion or split)"
                    )

        # 6. Day change sanity
        if day_change_pct is not None:
            if isinstance(day_change_pct, (int, float)) and not math.isnan(day_change_pct):
                if abs(day_change_pct) > self.DAY_CHANGE_MAX_PCT:
                    issues.append(f"Day change {day_change_pct}% exceeds {self.DAY_CHANGE_MAX_PCT}%")

                # Cross-check: day change vs previous close
                if previous_close and previous_close > 0:
                    implied_price = previous_close * (1 + day_change_pct / 100)
                    pct_diff = abs(price - implied_price) / implied_price * 100
                    if pct_diff > 2:
                        issues.append(
                            f"Price {price} inconsistent with day_change {day_change_pct}% "
                            f"and previous_close {previous_close}"
                        )

        # 7. Cross-source agreement
        if cross_source_price is not None and cross_source_price > 0:
            pct_diff = abs(price - cross_source_price) / cross_source_price * 100
            if pct_diff > self.CROSS_SOURCE_TOLERANCE_PCT:
                issues.append(
                    f"Price {price} from {source} differs {pct_diff:.1f}% from "
                    f"cross-source {cross_source_price} (tolerance {self.CROSS_SOURCE_TOLERANCE_PCT}%)"
                )
                # Disputed, but don't reject yet
                if not last_stored_record:
                    # No fallback, mark disputed and accept
                    return ValidationResult(
                        ValidationStatus.DISPUTED,
                        reason=issues[-1],
                        source=source
                    )

        # Determine outcome
        if issues:
            if not last_stored_record:
                # No fallback and we have issues: reject
                return ValidationResult(
                    ValidationStatus.REJECTED,
                    quarantine_reason=" | ".join(issues),
                    source=source
                )
            else:
                # We have fallback, mark disputed
                return ValidationResult(
                    ValidationStatus.DISPUTED,
                    reason=" | ".join(issues),
                    last_good_value=last_stored_record,
                    source=source
                )

        # All checks passed
        if cross_source_price is None:
            return ValidationResult(
                ValidationStatus.ACCEPTED_SINGLE_SOURCE,
                source=source
            )
        else:
            return ValidationResult(
                ValidationStatus.ACCEPTED,
                source=source
            )


def validate_stock_record(
    symbol: str,
    fetched_data: Dict[str, Any],
    source: str,
    last_stored: Optional[Dict[str, Any]] = None,
    known_symbols: Optional[List[str]] = None,
) -> ValidationResult:
    """High-level validation of a fetched stock record.

    Args:
        symbol: Stock symbol
        fetched_data: Dict with keys: price, timestamp, high_52w, low_52w, day_change_pct, etc.
        source: Data source
        last_stored: Last known good record for this symbol
        known_symbols: Valid symbols

    Returns:
        ValidationResult
    """
    validator = PriceValidator(known_symbols=known_symbols)

    return validator.validate(
        symbol=symbol,
        price=fetched_data.get("price"),
        timestamp=fetched_data.get("timestamp"),
        source=source,
        last_stored_record=last_stored,
        high_52w=fetched_data.get("high_52w"),
        low_52w=fetched_data.get("low_52w"),
        day_change_pct=fetched_data.get("day_change_pct"),
        previous_close=fetched_data.get("previous_close"),
        additional_data=fetched_data.get("additional_data"),
        cross_source_price=fetched_data.get("cross_source_price"),
    )
