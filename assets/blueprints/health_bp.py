"""
P1: Health Blueprint
Health checks, monitoring, logs, and system status endpoints.

Endpoints:
  - GET /api/health — Backend + Ollama health
  - GET /api/agents/health — Workflow cycle health
  - GET /api/agents/progress-report — Comprehensive agent statistics
"""

import datetime
import logging
import os
from fastapi import APIRouter

logger = logging.getLogger(__name__)

# Absolute path so the DB is found regardless of the working directory

health_bp = APIRouter(prefix="/api", tags=["health"])


def check_ollama_health():
    """Check if Ollama service is available."""
    try:
        from ollama_integration import check_ollama_health
        return check_ollama_health()
    except Exception:
        return False


def get_workflow_health_summary():
    """Get workflow health summary from database."""
    try:
        from pg_signals import get_workflow_health_summary as _summary
        return _summary()
    except Exception:
        return {"ok": False, "error": "Database unavailable"}


@health_bp.get("/health")
def health_check():
    """Check backend + Ollama health."""
    return {
        "backend": "ok",
        "ollama": "ok" if check_ollama_health() else "unavailable",
        "asOf": datetime.datetime.now().isoformat()
    }


@health_bp.get("/agents/health")
def agents_health():
    """Get workflow cycle health and any symbols on failure streaks."""
    health = get_workflow_health_summary()
    return {
        "status": "ok" if health.get("ok") else "error",
        "data": health,
        "asOf": datetime.datetime.now().isoformat()
    }


