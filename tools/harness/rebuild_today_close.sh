#!/bin/bash
# One-off: replace today's intraday close with the final close after 15:30 IST.
cd "/Users/pankajmaheshwari/Desktop/Code/testing/backtest/live-portfolio-tracker" || exit 1
TODAY=$(TZ=Asia/Kolkata date +%F)
echo "$(date '+%H:%M:%S') rebuild close for $TODAY" >> logs/daily_close.log
PYTHONPATH=db ./venv/bin/python -c "
import psycopg, datetime as dt
from dbconfig import TARGET
with psycopg.connect(TARGET) as c, c.cursor() as cur:
    cur.execute('DELETE FROM prices_daily WHERE trade_date = %s', (dt.date.fromisoformat('$TODAY'),))
    print('deleted intraday closes:', cur.rowcount)
    c.commit()
" >> logs/daily_close.log 2>&1
./venv/bin/python tools/harness/run_daily.py "$TODAY" >> logs/daily_close.log 2>&1
