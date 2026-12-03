#!/bin/bash
# Watches the backend on port 8000 and restarts it after 3 failed checks in a row.
# Checks every 60 seconds. Logs to logs/backend_watchdog.log.
# Runs as a background process, so it stops at a reboot or logout. launchd and cron cannot read the Desktop project.
PROJECT="/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker"
LOG="$PROJECT/logs/backend_watchdog.log"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export DATABASE_URL="$(grep -m1 '^DATABASE_URL=' /Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker/.env | cut -d= -f2-)"
log() { echo "$(date '+%F %H:%M:%S') $*" >> "$LOG"; }
fails=0
log "watchdog started (pid $$)"
while true; do
  if curl -s --max-time 10 -o /dev/null http://localhost:8000/api/health; then
    fails=0
  else
    fails=$((fails + 1))
    log "health check failed ($fails in a row)"
    if [ "$fails" -ge 3 ]; then
      log "restarting backend"
      cd "$PROJECT/assets" && nohup "$PROJECT/venv/bin/python" -m uvicorn backend:app --port 8000 >> "$PROJECT/logs/backend_native.log" 2>&1 &
      sleep 15
      fails=0
    fi
  fi
  sleep 60
done
