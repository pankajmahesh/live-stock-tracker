#!/bin/bash
# Health check for the stock system: PostgreSQL, backend (8000) and frontend (9000).
# Starts whichever is down. Runs from cron every 5 minutes. Logs to logs/healthcheck.log.
PROJECT="/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker"
PGDATA="$HOME/pgdata/portfolio15"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export DATABASE_URL="$(grep -m1 '^DATABASE_URL=' /Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker/.env | cut -d= -f2-)"
LOG="$PROJECT/logs/healthcheck.log"
mkdir -p "$PROJECT/logs"
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

# 1) PostgreSQL
if ! pg_isready -h localhost -p 5433 >/dev/null 2>&1; then
  log "postgres down: starting"
  pg_ctl -D "$PGDATA" -o "-p 5433" -l "$PGDATA/server.log" start >/dev/null 2>&1
  sleep 5
fi
pg_isready -h localhost -p 5433 >/dev/null 2>&1 && PG="ok" || PG="DOWN"

# 2) Backend
if ! curl -s --max-time 10 -o /dev/null http://localhost:8000/api/health; then
  if /usr/sbin/lsof -t -nP -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
    # Port 8000 is held by a hung backend. Starting a second copy only fails with "address already in use",
    # so restart the launchd-managed backend instead (kickstart -k kills the old process first).
    log "backend hung (port 8000 held, no response): restarting via launchd"
    launchctl kickstart -k "gui/$(id -u)/com.stockscreener.backend" >/dev/null 2>&1
  else
    log "backend down: starting"
    cd "$PROJECT/assets" && nohup "$PROJECT/venv/bin/python" -m uvicorn backend:app --port 8000 >> "$PROJECT/logs/backend_native.log" 2>&1 &
  fi
  sleep 12
fi
curl -s --max-time 10 -o /dev/null http://localhost:8000/api/health && BE="ok" || BE="DOWN"

# 2b) Backend descriptor watchdog: the backend leaks yfinance cache files (macOS limit is 256).
# Restart it through launchd before it hits the limit and goes hung.
BE_PID=$(/usr/sbin/lsof -t -nP -iTCP:8000 -sTCP:LISTEN 2>/dev/null | head -n1)
if [ -n "$BE_PID" ]; then
  FDS=$(/usr/sbin/lsof -a -p "$BE_PID" -d 0-9999 2>/dev/null | tail -n +2 | wc -l | tr -d ' ')
  if [ "$FDS" -gt 180 ]; then
    log "backend open files=$FDS (limit 256): restarting via launchd"
    launchctl kickstart -k "gui/$(id -u)/com.stockscreener.backend" >/dev/null 2>&1
    # Alert when restarts keep coming: a restart storm means a leak or a failing source, not a one-off.
    HOUR_AGO=$(date -v-60M '+%Y-%m-%d %H:%M:%S')
    RECENT=$(grep "restarting via launchd" "$PROJECT/logs/healthcheck.log" | tail -n 60 | awk -v t="$HOUR_AGO" '{ if ($1" "$2 >= t) n++ } END { print n+0 }')
    if [ "$RECENT" -ge 3 ]; then log "ALERT: backend restarted $RECENT times in the last hour (restart storm)"; fi
    sleep 15
    curl -s --max-time 10 -o /dev/null http://localhost:8000/api/health && BE="ok (restarted)" || BE="DOWN"
  fi
fi

# 3) Frontend (locked to port 9000)
if ! curl -s --max-time 10 -o /dev/null http://localhost:9000/; then
  log "frontend down: starting"
  cd "$PROJECT" && nohup npx vite --port 9000 --strictPort >> "$PROJECT/logs/frontend_native.log" 2>&1 &
  sleep 10
fi
curl -s --max-time 10 -o /dev/null http://localhost:9000/ && FE="ok" || FE="DOWN"

# 4) Ollama (reported only; it is started from the Ollama app)
curl -s --max-time 5 -o /dev/null http://localhost:11434/api/tags && OL="ok" || OL="not running"

log "postgres=$PG backend=$BE frontend=$FE ollama=$OL"

# Live price-feed stall watch; alerting is de-duplicated in its state file.
cd "$PROJECT" && ./.venv/bin/python tools/harness/stall_watch.py >> "$PROJECT/logs/stall_watch.log" 2>&1 || log "stall watch failed (see logs/stall_watch.log)"
