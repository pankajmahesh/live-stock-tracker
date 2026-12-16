#!/bin/bash
# Stop Backend + Health Check Service

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Stopping services..."

# Stop health check
if [ -f .health_check.pid ]; then
    HEALTH_PID=$(cat .health_check.pid)
    kill $HEALTH_PID 2>/dev/null && echo "✅ Health Check stopped (PID: $HEALTH_PID)" || echo "⚠️  Health Check already stopped"
    rm .health_check.pid
fi

# Stop backend
if [ -f .backend.pid ]; then
    BACKEND_PID=$(cat .backend.pid)
    kill $BACKEND_PID 2>/dev/null && echo "✅ Backend stopped (PID: $BACKEND_PID)" || echo "⚠️  Backend already stopped"
    rm .backend.pid
fi

# Force kill any remaining
pkill -9 -f "uvicorn.*backend:app" 2>/dev/null || true
sleep 1

echo "✅ All services stopped"
