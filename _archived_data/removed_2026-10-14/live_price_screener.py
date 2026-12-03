"""Live prices from Screener.in: latest price and day change per stock, into PostgreSQL.

Uses the logged-in Chrome session (one tab, one request per stock through the company chart endpoint).
Watchlist stocks (Top 15 and Nuwama legacy) are priced first. Writes price_quotes (source 'screener_live')
and updates stock_final.price and day_change_pct. Nothing is written when a stock returns no data.

Usage: ./venv/bin/python db/live_price_screener.py [--batch 40] [--limit N]
"""
import argparse
import json
import subprocess
import sys

import psycopg

TARGET = "postgresql://portfolio:portfolio_2026@localhost:5433/portfolio_tracker"
BATCH_JS = """(function(){
var ids=__IDS__;var out={};
for(var i=0;i<ids.length;i++){
  var x=new XMLHttpRequest();
  x.open('GET','/api/company/'+ids[i]+'/chart/?q=Price&days=5',false);
  try{x.send();}catch(e){out[ids[i]]=null;continue;}
  if(x.status!==200){out[ids[i]]=null;continue;}
  try{
    var j=JSON.parse(x.responseText);var v=j.datasets[0].values;
    if(v.length<2){out[ids[i]]=null;continue;}
    var last=v[v.length-1],prev=v[v.length-2];
    out[ids[i]]=[last[0],parseFloat(last[1]),parseFloat(prev[1])];
  }catch(e){out[ids[i]]=null;}
}
return JSON.stringify(out);})()"""


def fetch_batch(ids):
    js = BATCH_JS.replace("__IDS__", json.dumps(ids))
    script = f'''
tell application "Google Chrome"
  activate
  tell front window
    set t to make new tab with properties {{URL:"https://www.screener.in/"}}
  end tell
  repeat 60 times
    delay 0.5
    if (loading of t) is false then exit repeat
  end repeat
  delay 3
  set r to execute t javascript "{js}"
  try
    close t
  end try
  return r
end tell'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return json.loads(r.stdout.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT s.id, s.symbol, s.screener_id,
                   EXISTS (SELECT 1 FROM nuwama_legacy nl WHERE nl.security_id = s.id) AS watch
            FROM securities s WHERE s.screener_id IS NOT NULL
            ORDER BY watch DESC, s.symbol""")
        stocks = cur.fetchall()
    if args.limit:
        stocks = stocks[: args.limit]

    stats = {"priced": 0, "no_data": 0, "batches": 0}
    for i in range(0, len(stocks), args.batch):
        chunk = stocks[i:i + args.batch]
        by_id = {str(sc): (sid, sym) for sid, sym, sc, _ in chunk}
        result = fetch_batch([sc for _, _, sc, _ in chunk])
        stats["batches"] += 1
        with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
            for sc_key, val in result.items():
                sid, sym = by_id.get(str(sc_key), (None, None))
                if sid is None or not val:
                    stats["no_data"] += 1
                    continue
                quoted_date, price, prev = val
                if not price or not prev:
                    stats["no_data"] += 1
                    continue
                change = round((price / prev - 1) * 100, 4)
                cur.execute("""INSERT INTO price_quotes (security_id, quoted_at, price, day_change_pct, source)
                               VALUES (%s, now(), %s, %s, 'screener_live') ON CONFLICT DO NOTHING""",
                            (sid, price, change))
                cur.execute("""UPDATE stock_final SET price = %s, day_change_pct = %s, built_at = now(),
                                   field_sources = jsonb_set(jsonb_set(field_sources, '{price}',
                                       jsonb_build_object('source', 'screener_live', 'quote_date', %s), true),
                                       '{day_change_pct}', jsonb_build_object('source', 'screener_live'), true)
                               WHERE security_id = %s""", (price, change, quoted_date, sid))
                stats["priced"] += 1
            conn.commit()
    print(stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
