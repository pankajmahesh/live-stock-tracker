# P1: Flask Blueprints for Backend Refactoring (Oct 1-5)
# This module organizes backend.py endpoints into logical blueprints:
# - health_bp: Health checks, monitoring, logs
# - portfolio_bp: Portfolio data, stocks, holdings
# - learning_bp: Tier 1-3 learning endpoints
# - signals_bp: Conviction, alerts, watchlist
# - analysis_bp: Stock analysis, research

from .health_bp import health_bp
from .portfolio_bp import portfolio_bp
from .learning_bp import learning_bp
from .signals_bp import signals_bp
from .analysis_bp import analysis_bp

__all__ = [
    'health_bp',
    'portfolio_bp',
    'learning_bp',
    'signals_bp',
    'analysis_bp',
]
