#!/bin/bash
# Start backend on port 8000 (locked)
# Usage: ./start_backend.sh

PORT=8000

# Check if port is already in use
if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo "❌ Port $PORT is already in use!"
    echo "Kill it with: lsof -ti :$PORT | xargs kill -9"
    exit 1
fi

# Activate venv and start backend
cd "$(dirname "$0")"
source ../venv/bin/activate

echo "🚀 Starting backend on port $PORT..."
uvicorn backend:app --reload --port $PORT --host 0.0.0.0

# If we get here, backend crashed
echo "❌ Backend crashed on port $PORT"
exit 1
