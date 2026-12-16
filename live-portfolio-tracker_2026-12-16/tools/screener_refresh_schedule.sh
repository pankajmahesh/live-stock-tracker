#!/bin/bash
# Screener refresh at a fixed 2 workers. Skips pages already refreshed today.
P="/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker"
cd "$P" || exit 1
# cron and launchd start with a short PATH, so psql must be given its full path
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PSQL="/opt/homebrew/bin/psql"
LOGDIR="$P/logs/screener_schedule"; mkdir -p "$LOGDIR"
log() { echo "$(date '+%H:%M:%S') $*" >> "$P/logs/screener_schedule.log"; }
# Do not start a second capture while one is running. A lock directory holds the PID of the live run.
# (Matching on the script path with pgrep also matched the launching shell, which blocked manual starts.)
# Record who started this run: the parent process and the time. Added to find unexpected starts.
log "start: pid $$ parent $PPID ($(ps -o command= -p $PPID 2>/dev/null | cut -c1-160)) tty=$(tty 2>/dev/null) args=$*"
# Only run in the scheduled window (weekdays 15:45 to 18:00 IST). launchd also starts this job at odd hours
# (xpc events), which is not what we want. FORCE_SCREENER=1 bypasses the check for deliberate manual runs.
HHMM=$(TZ=Asia/Kolkata date +%H%M); DOW=$(TZ=Asia/Kolkata date +%u)
if [ -z "$FORCE_SCREENER" ] && { [ "$DOW" -gt 5 ] || [ "$HHMM" -lt 1545 ] || [ "$HHMM" -gt 1800 ]; }; then
  log "start at $HHMM (dow $DOW) is outside the 15:45-18:00 weekday window; not starting"
  exit 0
fi
LOCK="$LOGDIR/.running.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  OLD=$(cat "$LOCK/pid" 2>/dev/null)
  if [ -n "$OLD" ] && kill -0 "$OLD" 2>/dev/null; then
    log "another capture is already running (pid $OLD); not starting"
    exit 0
  fi
  rm -rf "$LOCK"; mkdir "$LOCK"
fi
echo $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT
START=$(date +%s); MAX_SECONDS=21600   # stop after 6 hours so a stuck browser cannot loop all night
remaining() {
  PGPASSWORD="$(grep -m1 '^PG_PASSWORD=' "$P/.env" | cut -d= -f2-)" "$PSQL" -h localhost -p 5433 -U portfolio -d portfolio_tracker -At -c "SELECT COUNT(*) FROM securities s WHERE NOT EXISTS (SELECT 1 FROM screener_pages p WHERE p.security_id=s.id AND p.as_of_date=CURRENT_DATE);"
}
for k in 0 1; do
  nohup ./venv/bin/python db/capture_screener_pages.py --sleep 3 --shard $k/2 >> "$LOGDIR/w2_$k.log" 2>&1 &
done
log "running with 2 workers only"
while [ "$(remaining)" != "0" ]; do
  sleep 60
  if [ $(( $(date +%s) - START )) -gt "$MAX_SECONDS" ]; then
    pkill -f "db/capture_screener_pages"
    log "time limit reached; stopping with $(remaining) stocks left"
    break
  fi
  if ! pgrep -f "db/capture_screener_pages" >/dev/null; then
    for k in 0 1; do
      nohup ./venv/bin/python db/capture_screener_pages.py --sleep 3 --shard $k/2 >> "$LOGDIR/w2_$k.log" 2>&1 &
    done
    log "restarted 2 workers"
  fi
done
log "refresh finished"

# Rebuild everything derived from the stored pages, so the dashboard, calendar and scores follow each capture.
for step in build_company_events build_company_documents build_company_peers build_peer_summary build_upcoming_events refresh_final; do
  if ./venv/bin/python "db/$step.py" >> "$P/logs/screener_schedule/rebuild.log" 2>&1; then
    log "rebuilt $step"
  else
    log "FAILED $step (see logs/screener_schedule/rebuild.log)"
  fi
done
log "all rebuilds done"
