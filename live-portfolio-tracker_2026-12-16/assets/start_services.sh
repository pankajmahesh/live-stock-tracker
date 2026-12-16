#!/bin/bash
# Start Backend + Health Check Service
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==============================================="
echo "🚀 Starting Portfolio Tracker Services"
echo "==============================================="

# Kill any existing processes
echo "Cleaning up existing processes..."
pkill -9 -f "uvicorn.*backend:app" 2>/dev/null || true
sleep 1

# Free port if needed
lsof -i :8000 2>/dev/null | grep -v COMMAND | awk '{print $2}' | xargs kill -9 2>/dev/null || true
sleep 1

# Start backend
echo ""
echo "1️⃣  Starting Backend (port 8000)..."
/usr/bin/python3 -m uvicorn backend:app --port 8000 > backend.log 2>&1 &
BACKEND_PID=$!
echo "   Backend PID: $BACKEND_PID"

# Wait for backend to start
sleep 5

# Check health
HEALTH_CHECK=$(curl -s http://localhost:8000/api/health 2>/dev/null | grep -q "ok" && echo "✅" || echo "❌")
echo "   Health: $HEALTH_CHECK"

# Start health check service
echo ""
echo "2️⃣  Starting Health Check Service (monitors every 30s)..."
python3 health_check_service.py > health_check.log 2>&1 &
HEALTH_PID=$!
echo "   Health Check PID: $HEALTH_PID"

# Save PIDs for reference
echo "$BACKEND_PID" > .backend.pid
echo "$HEALTH_PID" > .health_check.pid

echo ""
echo "==============================================="
echo "✅ Services Started Successfully!"
echo "==============================================="
echo ""
echo "📊 Backend: http://localhost:8000"
echo "🏥 Health Check: Running in background"
echo "📝 Backend Log: ./backend.log"
echo "📝 Health Log:  ./health_check.log"
echo ""
echo "To stop services:"
echo "  kill \$(cat .backend.pid)"
echo "  kill \$(cat .health_check.pid)"
echo ""
echo "To view logs:"
echo "  tail -f backend.log"
echo "  tail -f health_check.log"
echo ""
