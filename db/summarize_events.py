"""One-line summaries of company announcements, written by a cloud model (nemotron-3-super).

Only events without a summary are sent, newest first, so each announcement costs one call, once.
Output is stored in event_summaries and labelled as model text. It is not a trading signal.
Usage: OLLAMA_API_KEY=... ./venv/bin/python db/summarize_events.py [LIMIT]
"""
import json
import os
import sys
import urllib.request

import psycopg

from dbconfig import TARGET
MODEL = "nemotron-3-super"
BASE = os.environ.get("OLLAMA_URL", "https://ollama.com").rstrip("/")
KEY = os.environ.get("OLLAMA_API_KEY", "")
PROMPT = """You summarise Indian stock exchange filings for investors. Read this announcement and reply with JSON only:
{"summary": "<one plain sentence, max 25 words, what happened>", "category": "<News|Earnings|Corp Action|Dividends|Management|Other>", "direction": "<positive|negative|neutral>"}
Company: %s
Announcement: %s
Detail: %s"""


def ask(symbol, title, detail):
    body = json.dumps({"model": MODEL, "prompt": PROMPT % (symbol, title, detail or "none"),
                       "stream": False, "format": "json", "think": False,
                       "options": {"temperature": 0.2}}).encode()
    headers = {"Content-Type": "application/json"}
    if KEY:
        headers["Authorization"] = f"Bearer {KEY}"
    req = urllib.request.Request(f"{BASE}/api/generate", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(json.load(r).get("response", "{}"))


def main(limit):
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT e.security_id, s.symbol, e.event_time, e.title, e.detail
                       FROM company_events e JOIN securities s ON s.id = e.security_id
                       LEFT JOIN event_summaries x ON x.security_id = e.security_id
                            AND x.event_time = e.event_time AND x.title = e.title
                       WHERE x.security_id IS NULL
                       ORDER BY e.event_time DESC LIMIT %s""", (limit,))
        todo = cur.fetchall()
    done = failed = 0
    for sid, sym, t, title, detail in todo:
        try:
            out = ask(sym, title, detail)
            with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
                cur.execute("""INSERT INTO event_summaries (security_id, event_time, title, summary, llm_category, direction, model)
                               VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                            (sid, t, title, out.get("summary"), out.get("category"), out.get("direction"), MODEL))
                conn.commit()
            done += 1
            print(f"{done}/{len(todo)} {sym}: {out.get('summary')}", flush=True)
        except Exception as e:
            failed += 1
            print(f"failed {sym}: {e}", flush=True)
    print(f"finished: {done} summarised, {failed} failed", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
