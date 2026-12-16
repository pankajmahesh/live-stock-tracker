"""Tests for data validator. Ensures no junk data reaches the DB."""
import pytest
from datetime import datetime, timedelta
import math

from data_validator import PriceValidator, ValidationStatus, validate_stock_record


class TestPriceValidator:
    """Test suite for PriceValidator."""

    @pytest.fixture
    def validator(self):
        """Create validator with test symbols."""
        return PriceValidator(known_symbols=["RELIANCE", "HCLTECH", "INFY"])

    def test_valid_price_accepted(self, validator):
        """Valid price should be accepted."""
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            high_52w=3000.0,
            low_52w=2000.0,
        )
        assert result.status in [ValidationStatus.ACCEPTED, ValidationStatus.ACCEPTED_SINGLE_SOURCE]

    def test_negative_price_rejected(self, validator):
        """Negative price should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=-100.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED
        assert "positive" in result.quarantine_reason.lower()

    def test_zero_price_rejected(self, validator):
        """Zero price should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=0.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED

    def test_nan_price_rejected(self, validator):
        """NaN price should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=math.nan,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED
        assert "nan" in result.quarantine_reason.lower()

    def test_infinity_price_rejected(self, validator):
        """Infinity price should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=math.inf,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED

    def test_none_price_rejected(self, validator):
        """None price should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=None,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED

    def test_unknown_symbol_rejected(self, validator):
        """Unknown symbol should be rejected."""
        result = validator.validate(
            symbol="FAKESYMBOL",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED
        assert "universe" in result.quarantine_reason.lower()

    def test_stale_timestamp_rejected(self, validator):
        """Stale timestamp (>24 hours) should be rejected."""
        old_time = (datetime.utcnow() - timedelta(days=2)).isoformat() + "Z"
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=old_time,
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED
        assert "stale" in result.quarantine_reason.lower()

    def test_invalid_timestamp_rejected(self, validator):
        """Invalid timestamp format should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp="not-a-timestamp",
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED
        assert "invalid" in result.quarantine_reason.lower()

    def test_missing_timestamp_rejected(self, validator):
        """Missing timestamp should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=None,
            source="google_finance",
        )
        assert result.status == ValidationStatus.REJECTED

    def test_high_below_low_rejected(self, validator):
        """52w high < low should be rejected."""
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            high_52w=2000.0,
            low_52w=3000.0,
        )
        assert result.status == ValidationStatus.REJECTED

    def test_price_outside_52w_range_disputed(self, validator):
        """Price outside 52w range should be disputed if fallback exists."""
        last_stored = {"current_price": 2000.0}
        result = validator.validate(
            symbol="RELIANCE",
            price=100.0,  # Way outside range
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            high_52w=3000.0,
            low_52w=2000.0,
            last_stored_record=last_stored,
        )
        # Should be disputed due to fallback, or rejected if no fallback
        assert result.status in [ValidationStatus.DISPUTED, ValidationStatus.REJECTED]

    def test_unit_confusion_price_jump_disputed(self, validator):
        """Price jump >5x should be flagged as unit confusion."""
        last_stored = {"current_price": 1000.0}
        result = validator.validate(
            symbol="RELIANCE",
            price=10000.0,  # 10x jump
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            last_stored_record=last_stored,
        )
        # Should be disputed since we have fallback
        assert result.status in [ValidationStatus.DISPUTED, ValidationStatus.REJECTED]

    def test_excessive_day_change_disputed(self, validator):
        """Day change >20% should be flagged."""
        last_stored = {"current_price": 2000.0}
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            day_change_pct=25.0,  # 25% exceeds 20% threshold
            last_stored_record=last_stored,
        )
        # Could be disputed or rejected depending on other factors
        assert result.status != ValidationStatus.ACCEPTED

    def test_cross_source_agreement_within_tolerance(self, validator):
        """Prices within 2% should be marked as accepted."""
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            cross_source_price=2504.0,  # 0.16% diff
        )
        assert result.status == ValidationStatus.ACCEPTED

    def test_cross_source_disagreement_disputed(self, validator):
        """Prices differing >2% should be disputed if fallback exists."""
        last_stored = {"current_price": 2500.0}
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            cross_source_price=2600.0,  # 4% diff
            last_stored_record=last_stored,
        )
        assert result.status == ValidationStatus.DISPUTED

    def test_all_valid_fields(self, validator):
        """Record with all valid fields should be accepted."""
        result = validator.validate(
            symbol="RELIANCE",
            price=2500.0,
            timestamp=datetime.utcnow().isoformat() + "Z",
            source="google_finance",
            high_52w=3000.0,
            low_52w=2000.0,
            day_change_pct=1.5,
            previous_close=2463.0,
        )
        assert result.status in [ValidationStatus.ACCEPTED, ValidationStatus.ACCEPTED_SINGLE_SOURCE]


class TestHighLevelValidation:
    """Test high-level validate_stock_record function."""

    def test_simple_valid_record(self):
        """Test with simple valid record."""
        fetched_data = {
            "price": 2500.0,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "high_52w": 3000.0,
            "low_52w": 2000.0,
        }

        result = validate_stock_record(
            symbol="RELIANCE",
            fetched_data=fetched_data,
            source="google_finance",
            known_symbols=["RELIANCE", "HCLTECH"],
        )

        assert result.status in [ValidationStatus.ACCEPTED, ValidationStatus.ACCEPTED_SINGLE_SOURCE]

    def test_record_with_fallback_and_dispute(self):
        """Test disputed record falls back to last stored."""
        fetched_data = {
            "price": 5000.0,  # Way too high
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "high_52w": 3000.0,
            "low_52w": 2000.0,
        }

        last_stored = {
            "current_price": 2500.0,
            "high_52w": 3000.0,
            "low_52w": 2000.0,
        }

        result = validate_stock_record(
            symbol="RELIANCE",
            fetched_data=fetched_data,
            source="google_finance",
            last_stored=last_stored,
            known_symbols=["RELIANCE"],
        )

        assert result.status == ValidationStatus.DISPUTED
        assert result.last_good_value == last_stored
