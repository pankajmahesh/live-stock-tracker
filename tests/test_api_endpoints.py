"""Integration tests for API endpoints."""
import pytest
import asyncio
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


@pytest.mark.skipif(not HAS_FASTAPI, reason="FastAPI not installed")


@pytest.mark.skipif(not HAS_FASTAPI, reason="FastAPI not installed")
class TestAPIErrorHandling:
    """Test API error handling."""

    @pytest.fixture
    def client(self):
        return TestClient(app)


    def test_endpoint_not_found(self, client):
        """Test 404 for non-existent endpoints."""
        response = client.get("/api/nonexistent/endpoint")

        assert response.status_code == 404
