#!/bin/bash
# Runs the Screener capture once per weekday at 16:00 IST (then the rebuilds in screener_refresh_schedule.sh).
# Started in a tmux session from Terminal, which has Desktop access (launchd and cron do not).
P="/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker"
cd "$P" || exit 1
LOG="$P/logs/screener_daily_loop.log"
log() { echo "$(date '+%F %H:%M:%S') $*" >> "$LOG"; }
log "daily loop started"
while true; do
  today=$(TZ=Asia/Kolkata date +%F)
  dow=$(TZ=Asia/Kolkata date +%u)
  now=$(TZ=Asia/Kolkata date +%H%M)
  if [ "$dow" -le 5 ] && [ "$now" -ge 1600 ] && [ "$(cat "$P/logs/screener_daily_last_run" 2>/dev/null)" != "$today" ]; then
    log "starting capture for $today"
    bash tools/screener_refresh_schedule.sh
    echo "$today" > "$P/logs/screener_daily_last_run"
    log "capture for $today finished"
  fi
  sleep 60
done
