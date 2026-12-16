#!/bin/bash
# Runs the backend for launchd (keeps running, restarts if it stops)
export DATABASE_URL="$(grep -m1 '^DATABASE_URL=' /Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker/.env | cut -d= -f2-)"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
cd "/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker/assets" || exit 1
exec "/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker/venv/bin/python" -m uvicorn backend:app --port 8000
