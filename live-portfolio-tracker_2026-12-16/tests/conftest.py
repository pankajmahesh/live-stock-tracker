"""Pytest fixtures and configuration."""
import pytest
import sqlite3
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

# Add assets directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "assets"))


@pytest.fixture
def temp_db():
    """Create temporary test database."""
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def test_db_connection(temp_db):
    """Return test database connection."""
    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


@pytest.fixture
def sample_stock_symbols():
    """Real NSE stock symbols for testing."""
    return {
        "HCLTECH": {"yahoo": "HCLTECH.NS", "name": "HCL Technologies"},
        "TCS": {"yahoo": "TCS.NS", "name": "Tata Consultancy Services"},
        "INFY": {"yahoo": "INFY.NS", "name": "Infosys"},
        "WIPRO": {"yahoo": "WIPRO.NS", "name": "Wipro"}
    }


@pytest.fixture
def sample_prediction_data():
    """Sample prediction data for testing."""
    return {
        "symbol": "HCLTECH",
        "predicted_direction": "BUY",
        "conviction_score": 0.65,
        "analysis_insight": "Strong uptrend with positive news",
        "analysis_model": "qwen2.5:7b",
        "price_at_prediction": 1246.50
    }


@pytest.fixture
def sample_outcome_data():
    """Sample outcome data for testing."""
    return {
        "symbol": "HCLTECH",
        "predicted_direction": "BUY",
        "actual_direction": "UP",
        "confidence_match": True,
        "price_change_pct": 1.25,
        "model_name": "qwen2.5:7b"
    }


@pytest.fixture
def sample_signal_data():
    """Sample feature signal data for testing."""
    return {
        "symbol": "HCLTECH",
        "date": datetime.now().date().isoformat(),
        "news_sentiment": 0.65,
        "news_count": 3,
        "news_intensity": 0.3,
        "earnings_announced": False,
        "insider_net_buying": None,
        "analyst_buy_pct": None
    }
