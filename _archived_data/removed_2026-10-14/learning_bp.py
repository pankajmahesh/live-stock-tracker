"""
P1: Learning Blueprint
Tier 1-3 learning system endpoints for model weights, feature importance, and sector patterns.

Endpoints:
  - GET /api/learning/status — Overall learning system status
  - GET /api/learning/symbol/{symbol} — Per-symbol learning data
  - POST /api/learning/trigger-eod-eval — Trigger EOD evaluation
  - GET /api/learning/features/{symbol} — Feature importance for symbol
  - POST /api/learning/trigger-tier2-learn — Trigger Tier 2 learning
"""

import datetime
import logging
import os
from fastapi import APIRouter
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Absolute path so the DB is found regardless of the working directory
DB_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "portfolio.db")

learning_bp = APIRouter(prefix="/api/learning", tags=["learning"])


@learning_bp.get("/status")
async def learning_status():
    """Get overall learning system status (Tier 1-3)."""
    try:
        import sqlite3

        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Tier 1: Model weights (Sep 17+)
        cursor.execute("SELECT COUNT(*) as count FROM model_accuracy_log")
        tier1_count = cursor.fetchone()["count"]

        # Tier 2: Feature importance (Sep 22+)
        cursor.execute("SELECT COUNT(*) as count FROM feature_importance_log")
        tier2_count = cursor.fetchone()["count"]

        # Tier 3: Sector patterns (Oct 1+)
        cursor.execute("SELECT COUNT(*) as count FROM sector_patterns_log")
        tier3_count = cursor.fetchone()["count"]

        # Learning progress
        cursor.execute("""
            SELECT
              COUNT(*) as total_predictions,
              COUNT(DISTINCT symbol) as unique_stocks,
              ROUND(AVG(CASE WHEN direction_correct THEN 1 ELSE 0 END) * 100, 1) as accuracy_pct
            FROM agent_predictions
        """)
        progress = dict(cursor.fetchone())

        conn.close()

        return {
            "status": "operational",
            "timestamp": datetime.datetime.now().isoformat(),
            "tiers": {
                "tier1_model_weights": {
                    "enabled": True,
                    "active_since": "2024-09-17",
                    "records": tier1_count,
                    "status": "collecting" if tier1_count < 500 else "converged"
                },
                "tier2_feature_importance": {
                    "enabled": tier2_count > 0,
                    "active_since": "2024-09-22",
                    "records": tier2_count,
                    "status": "collecting" if tier2_count < 500 else "learning"
                },
                "tier3_sector_patterns": {
                    "enabled": tier3_count > 0,
                    "active_since": "2024-10-01",
                    "records": tier3_count,
                    "status": "collecting" if tier3_count < 1000 else "optimizing"
                }
            },
            "overall_progress": {
                "total_predictions": progress.get("total_predictions", 0),
                "unique_stocks": progress.get("unique_stocks", 0),
                "accuracy_percent": progress.get("accuracy_pct", 0),
                "samples_needed_for_convergence": max(0, 500 - tier1_count)
            }
        }

    except Exception as e:
        logger.error(f"Failed to get learning status: {e}")
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }


@learning_bp.get("/symbol/{symbol}")
def learning_symbol_data(symbol: str):
    """Get per-symbol learning data (predictions, outcomes, accuracy)."""
    symbol = symbol.upper()

    try:
        import sqlite3

        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Predictions for symbol
        cursor.execute("""
            SELECT
              predicted_direction,
              COUNT(*) as count,
              ROUND(AVG(conviction_score), 2) as avg_conviction
            FROM agent_predictions
            WHERE symbol = ?
            GROUP BY predicted_direction
        """, (symbol,))
        predictions = [dict(row) for row in cursor.fetchall()]

        # Accuracy for symbol
        cursor.execute("""
            SELECT
              COUNT(*) as total,
              SUM(CASE WHEN direction_correct THEN 1 ELSE 0 END) as correct,
              ROUND(SUM(CASE WHEN direction_correct THEN 1 ELSE 0 END)::NUMERIC / COUNT(*) * 100, 1) as accuracy_pct
            FROM agent_predictions
            WHERE symbol = ?
        """, (symbol,))
        accuracy = dict(cursor.fetchone())

        # Recent predictions
        cursor.execute("""
            SELECT
              predicted_direction,
              conviction_score,
              direction_correct,
              timestamp
            FROM agent_predictions
            WHERE symbol = ?
            ORDER BY timestamp DESC
            LIMIT 10
        """, (symbol,))
        recent = [dict(row) for row in cursor.fetchall()]

        conn.close()

        return {
            "symbol": symbol,
            "predictions_by_type": predictions,
            "accuracy": {
                "total_predictions": accuracy.get("total", 0),
                "correct": accuracy.get("correct", 0),
                "accuracy_percent": accuracy.get("accuracy_pct", 0)
            },
            "recent_predictions": recent[:5],
            "timestamp": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to get learning data for {symbol}: {e}")
        return {
            "symbol": symbol,
            "status": "error",
            "error": str(e)
        }


@learning_bp.post("/trigger-eod-eval")
async def trigger_eod_evaluation():
    """Manually trigger EOD evaluation job."""
    try:
        from scheduler import trigger_eod_evaluation as _trigger
        result = await _trigger()

        return {
            "status": "triggered",
            "message": "EOD evaluation job queued",
            "result": result,
            "timestamp": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to trigger EOD eval: {e}")
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }


@learning_bp.get("/features/{symbol}")
def learning_features(symbol: str):
    """Get feature importance for symbol."""
    symbol = symbol.upper()

    try:
        import sqlite3

        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Feature importance
        cursor.execute("""
            SELECT
              feature_name,
              importance_score,
              contribution_to_conviction,
              timestamp
            FROM feature_importance_log
            WHERE symbol = ?
            ORDER BY importance_score DESC
            LIMIT 20
        """, (symbol,))
        features = [dict(row) for row in cursor.fetchall()]

        conn.close()

        return {
            "symbol": symbol,
            "feature_count": len(features),
            "features": features,
            "timestamp": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to get features for {symbol}: {e}")
        return {
            "symbol": symbol,
            "status": "error",
            "error": str(e)
        }


@learning_bp.post("/trigger-tier2-learn")
async def trigger_tier2_learning():
    """Manually trigger Tier 2 feature importance learning."""
    try:
        from learning_engine import compute_feature_importance

        # Trigger async learning
        result = await compute_feature_importance()

        return {
            "status": "triggered",
            "message": "Tier 2 learning job queued",
            "result": result,
            "timestamp": datetime.datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"Failed to trigger Tier 2 learning: {e}")
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }
