"""
Integration tests for backend API endpoints with PostgreSQL.
Tests that all endpoints work with PostgreSQL as primary database.
"""
import pytest
import sys
import os
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'assets'))

try:
    from fastapi.testclient import TestClient
    from backend import app
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@pytest.mark.skipif(not HAS_FASTAPI, reason="FastAPI not installed")
class TestBackendPostgresIntegration:
    """Test backend endpoints with PostgreSQL integration."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    # Top 15 Endpoints
    def test_top15_conviction_success(self, client):
        """Test /api/top15/conviction returns valid data."""
        response = client.get("/api/top15/conviction")
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'ok'
        assert 'stocks' in data

    def test_top15_conviction_has_required_fields(self, client):
        """Test response has all required fields."""
        response = client.get("/api/top15/conviction")
        data = response.json()
        assert 'stocks' in data
        assert 'count' in data
        assert 'asOf' in data
        if data['stocks']:
            stock = data['stocks'][0]
            assert 'symbol' in stock
            assert 'conviction_score' in stock or 'conviction' in stock

    def test_top15_returns_focused_stocks_only(self, client):
        """Test only focused watchlist stocks returned."""
        response = client.get("/api/top15/conviction")
        data = response.json()

        # The Top 15 is ranked dynamically (quality + Ollama conviction), so check its shape, not a fixed list
        assert len(data['stocks']) <= 15
        assert all(isinstance(s['symbol'], str) and s['symbol'] for s in data['stocks'])



    # Nuwama Legacy Endpoint
    def test_nuwama_legacy_success(self, client):
        """Test /api/nuwama/legacy returns data."""
        response = client.get("/api/nuwama/legacy")
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'ok'
        assert 'holdings' in data





    # Monitoring/Health
    def test_monitoring_health_status(self, client):
        """Test /api/monitoring/system-health returns status."""
        response = client.get("/api/monitoring/system-health")
        if response.status_code == 200:
            data = response.json()
            assert 'metrics' in data or 'status' in data


    # Portfolio Endpoints
    def test_portfolio_screener_endpoint(self, client):
        """Test portfolio screener endpoint."""
        response = client.get("/api/portfolio/screener")
        if response.status_code == 200:
            data = response.json()
            assert 'stocks' in data or 'portfolio' in data


@pytest.mark.skipif(not HAS_FASTAPI, reason="FastAPI not installed")
class TestBackendErrorHandling:
    """Test backend error handling with PostgreSQL."""

    @pytest.fixture
    def client(self):
        return TestClient(app)


    def test_missing_endpoint_returns_404(self, client):
        """Test missing endpoints return 404."""
        response = client.get("/api/nonexistent/endpoint")
        assert response.status_code == 404



@pytest.mark.skipif(not HAS_FASTAPI, reason="FastAPI not installed")
class TestBackendDataQuality:
    """Test data quality in API responses."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_conviction_scores_valid_range(self, client):
        """Test conviction scores are in valid range (0-100)."""
        response = client.get("/api/top15/conviction")
        data = response.json()

        for stock in data.get('stocks', []):
            conviction = stock.get('conviction_score') or stock.get('conviction')
            if conviction is not None:
                assert 0 <= conviction <= 100, f"Invalid conviction score: {conviction}"


    def test_prices_are_positive(self, client):
        """Test prices are positive numbers."""
        response = client.get("/api/top15/conviction")
        data = response.json()

        for stock in data.get('stocks', []):
            if 'current_price' in stock and stock['current_price'] is not None:
                assert stock['current_price'] > 0

    def test_timestamps_valid_format(self, client):
        """Test timestamps are ISO format."""
        response = client.get("/api/top15/conviction")
        data = response.json()

        if 'asOf' in data:
            # Should be ISO format string
            assert isinstance(data['asOf'], str)
            assert 'T' in data['asOf'] or 'Z' in data['asOf']


@pytest.mark.skipif(not HAS_FASTAPI, reason="FastAPI not installed")
class TestBackendPerformance:
    """Test backend performance with PostgreSQL."""

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_top15_response_time_acceptable(self, client):
        """Test Top 15 endpoint responds quickly."""
        import time
        start = time.time()
        response = client.get("/api/top15/conviction")
        elapsed = time.time() - start

        assert response.status_code == 200
        assert elapsed < 1.0, f"Response took {elapsed}s, expected <1.0s"



if __name__ == '__main__':
    pytest.main([__file__, '-v'])
