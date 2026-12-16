#!/bin/bash
# Production-ready: Live Portfolio Tracker System Startup
# Frontend: 9000 (locked, Vite dev server)
# Backend: 8000 (locked, Uvicorn)
# Services: Scheduler, Agent Manager, Tier 2 Monitoring
# Usage: ./START_SYSTEM.sh [--production]

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND_PORT=8000
FRONTEND_PORT=9000
PRODUCTION=${1:-}

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() { echo -e "${GREEN}✅${NC} $1"; }
log_error() { echo -e "${RED}❌${NC} $1"; }
log_warn() { echo -e "${YELLOW}⚠️${NC} $1"; }

echo "=============================================="
echo "🚀 Live Portfolio Tracker — System Startup"
echo "=============================================="
echo ""

# 1. PRE-FLIGHT CHECKS
echo "🔍 Running pre-flight checks..."

# Check Python
if ! command -v python3 &> /dev/null; then
    log_error "Python 3 not found!"
    exit 1
fi

# Check Node.js
if ! command -v node &> /dev/null; then
    log_error "Node.js not found! Install from nodejs.org"
    exit 1
fi

# Check npm
if ! command -v npm &> /dev/null; then
    log_error "npm not found!"
    exit 1
fi

# Check if Ollama is running (for Tier 2 learning)
if ! curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
    log_warn "Ollama not running on localhost:11434 (optional for Tier 2)"
    log_warn "To enable: ollama serve &"
fi

log_info "Pre-flight checks passed"

# 2. SETUP VENV
echo ""
echo "📦 Checking Python environment..."

if [ ! -d "$PROJECT_ROOT/venv" ]; then
    log_warn "Virtual environment not found, creating..."
    python3 -m venv "$PROJECT_ROOT/venv"
    source "$PROJECT_ROOT/venv/bin/activate"
    pip install -q -r "$PROJECT_ROOT/assets/requirements.txt" 2>/dev/null || true
else
    source "$PROJECT_ROOT/venv/bin/activate"
fi

log_info "Python environment ready"

# 3. CLEANUP
echo ""
echo "🧹 Cleaning up old processes..."
pkill -f "uvicorn backend" 2>/dev/null || true
pkill -f "npm.*dev\|npm.*start" 2>/dev/null || true
pkill -f "python.*agent_manager\|python.*scheduler" 2>/dev/null || true
sleep 2

# Kill processes on ports if needed
lsof -ti :$BACKEND_PORT 2>/dev/null | xargs kill -9 2>/dev/null || true
lsof -ti :$FRONTEND_PORT 2>/dev/null | xargs kill -9 2>/dev/null || true
sleep 1

# 4. START BACKEND
echo ""
echo "📦 Starting Backend on port $BACKEND_PORT..."
cd "$PROJECT_ROOT/assets"

# Check port availability
if lsof -Pi :$BACKEND_PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    log_error "Port $BACKEND_PORT already in use!"
    exit 1
fi

# Start with appropriate settings
if [ "$PRODUCTION" = "--production" ]; then
    nohup uvicorn backend:app --port $BACKEND_PORT --host 0.0.0.0 --workers 4 > /tmp/backend.log 2>&1 &
else
    nohup uvicorn backend:app --reload --port $BACKEND_PORT --host 0.0.0.0 > /tmp/backend.log 2>&1 &
fi

BACKEND_PID=$!
echo "   PID: $BACKEND_PID"

# Wait for backend to start
sleep 3

# Verify backend is healthy
RETRIES=0
MAX_RETRIES=5
while [ $RETRIES -lt $MAX_RETRIES ]; do
    if curl -s http://localhost:$BACKEND_PORT/api/health > /dev/null 2>&1; then
        log_info "Backend is responding"
        break
    fi
    RETRIES=$((RETRIES + 1))
    if [ $RETRIES -lt $MAX_RETRIES ]; then
        echo "   Waiting for backend... ($RETRIES/$MAX_RETRIES)"
        sleep 2
    else
        log_error "Backend failed to start"
        cat /tmp/backend.log
        exit 1
    fi
done

# 5. START FRONTEND
echo ""
echo "🎨 Starting Frontend on port $FRONTEND_PORT..."
cd "$PROJECT_ROOT"

# Check if node_modules exists
if [ ! -d "node_modules" ]; then
    log_warn "Installing npm dependencies (one-time)..."
    npm install -q > /tmp/npm_install.log 2>&1 || {
        log_error "npm install failed"
        cat /tmp/npm_install.log
        exit 1
    }
fi

# Check port availability
if lsof -Pi :$FRONTEND_PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    log_error "Port $FRONTEND_PORT already in use!"
    kill $BACKEND_PID 2>/dev/null || true
    exit 1
fi

# Start Vite dev server (not npm start)
nohup npm run dev > /tmp/frontend.log 2>&1 &
FRONTEND_PID=$!
echo "   PID: $FRONTEND_PID"

sleep 4

# 6. START SCHEDULER (Agent Manager)
echo ""
echo "⚙️  Starting Scheduler..."
cd "$PROJECT_ROOT/assets"

nohup python3 scheduler.py > /tmp/scheduler.log 2>&1 &
SCHEDULER_PID=$!
echo "   PID: $SCHEDULER_PID"

log_info "Scheduler started"

# 7. START TIER 2 MONITORING
echo ""
echo "📊 Starting Tier 2 Monitoring..."

# Create monitoring wrapper
cat > /tmp/tier2_monitor.py << 'TIER2EOF'
import sys; sys.path.insert(0, '/tmp')
from assets.tier2_24h_monitor import check_conviction
import time

while True:
    try:
        data = check_conviction()
        if data['alert']:
            print(f"🚨 ALERT: Conviction {data['conviction']}% below threshold!")
    except Exception as e:
        print(f"Monitoring error: {e}")
    time.sleep(3600)  # Check hourly
TIER2EOF

nohup python3 -c "exec(open('/tmp/tier2_monitor.py').read())" > /tmp/tier2_monitor.log 2>&1 &
TIER2_PID=$!
echo "   PID: $TIER2_PID"

log_info "Tier 2 monitoring started"

# 8. STARTUP SUMMARY
echo ""
echo "=============================================="
echo "✅ System Running!"
echo "=============================================="
echo ""
echo "📍 Frontend:        http://localhost:$FRONTEND_PORT"
echo "📍 Backend:         http://localhost:$BACKEND_PORT"
echo "📍 API Docs:        http://localhost:$BACKEND_PORT/docs"
echo "📍 Health Check:    http://localhost:$BACKEND_PORT/api/health"
echo ""
echo "🔧 Services Running:"
echo "   Backend    (PID: $BACKEND_PID)"
echo "   Frontend   (PID: $FRONTEND_PID)"
echo "   Scheduler  (PID: $SCHEDULER_PID)"
echo "   Tier 2 Mon (PID: $TIER2_PID)"
echo ""
echo "📝 Logs:"
echo "   tail -f /tmp/backend.log"
echo "   tail -f /tmp/frontend.log"
echo "   tail -f /tmp/scheduler.log"
echo "   tail -f /tmp/tier2_monitor.log"
echo ""
echo "🛑 To stop all services:"
echo "   kill $BACKEND_PID $FRONTEND_PID $SCHEDULER_PID $TIER2_PID"
echo ""
echo "🌐 Ready for Oct 1 checkpoint!"
echo ""

# Save PIDs to file for easy cleanup
echo "$BACKEND_PID" > /tmp/lpt.pids
echo "$FRONTEND_PID" >> /tmp/lpt.pids
echo "$SCHEDULER_PID" >> /tmp/lpt.pids
echo "$TIER2_PID" >> /tmp/lpt.pids

# Keep script running
wait
