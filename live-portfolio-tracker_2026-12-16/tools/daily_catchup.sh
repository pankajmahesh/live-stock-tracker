#!/bin/bash
# Catch-up run for a missed weekday: close, indicators, Screener capture, then the pipeline.
# Run it under caffeinate so the Mac stays awake until it finishes.
P="/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker"
cd "$P" || exit 1
L="$P/logs/daily_catchup.log"
log() { echo "$(date '+%F %H:%M:%S') $*" >> "$L"; }
log "catch-up started"
./venv/bin/python db/append_daily_close.py >> logs/daily_close.log 2>&1 && log "close done" || log "close FAILED"
./venv/bin/python db/compute_indicators.py --days 5 >> logs/compute_indicators.log 2>&1 && log "indicators done" || log "indicators FAILED"
bash tools/screener_refresh_schedule.sh; log "capture script exited"
./venv/bin/python db/daily_pipeline.py >> logs/daily_pipeline.log 2>&1 && log "pipeline done" || log "pipeline FAILED"
log "catch-up finished"
