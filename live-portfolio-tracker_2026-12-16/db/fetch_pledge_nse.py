"""Fetch the promoter-group pledge % for each security from NSE shareholding-pattern filings.

For each symbol: NSE shareholding API -> latest filing (XBRL URL) -> context
'ShareholdingOfPromoterAndPromoterGroup' -> EncumberedShareUnderPledgedAsPercentageOfTotalNumberOfShares.
Writes pledge_disclosures. Results are cached per run date in data/pledge/ (one JSON per symbol).
Pacing: one request at a time, a pause between symbols. Stops on HTTP 403 or 429 (NSE blocking).
Usage: python db/fetch_pledge_nse.py [--only SYMBOL,...] [--sleep 1.5]
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time

import psycopg
import requests
from psycopg.types.json import Jsonb

from dbconfig import TARGET
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.path.join(ROOT, "data", "pledge")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"
CONTEXT = "ShareholdingOfPromoterAndPromoterGroup_ContextI"
PLEDGE_TAG = "EncumberedShareUnderPledgedAsPercentageOfTotalNumberOfShares"


class Blocked(Exception):
    pass


def new_session():
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    s.get("https://www.nseindia.com/", timeout=30)   # sets the cookies NSE needs for its API
    return s


def get(s, url, referer="https://www.nseindia.com/"):
    r = s.get(url, headers={"Referer": referer}, timeout=60)
    if r.status_code in (403, 429):
        raise Blocked(f"HTTP {r.status_code}")
    r.raise_for_status()
    return r


def latest_filing(s, symbol):
    r = get(s, f"https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol={symbol}")
    records = [x for x in r.json() if x.get("xbrl")]
    if not records:
        return None
    records.sort(key=lambda x: dt.datetime.strptime(x["date"], "%d-%b-%Y"), reverse=True)
    return records[0]


def pledge_from_xbrl(xml):
    """Promoter-group pledge %. The filing first states whether any promoter shares are pledged.
    'false' means 0%. 'true' means the percentage tag must be present."""
    flag = re.search(r'<in-bse-shp:WhetherAnySharesHeldByPromotersAreEncumberedUnderPledgedForPromoterAndPromoterGroup'
                     r' contextRef="MainI"[^>]*>(true|false)<', xml)
    if flag and flag.group(1) == "false":
        return 0.0
    m = re.search(r'<in-bse-shp:' + PLEDGE_TAG + r' contextRef="' + CONTEXT + r'"[^>]*>([^<]+)<', xml)
    if not m:
        return None
    return round(float(m.group(1)) * 100, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--sleep", type=float, default=1.5)
    args = ap.parse_args()
    os.makedirs(CACHE, exist_ok=True)
    today = dt.date.today().isoformat()

    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        if args.only:
            cur.execute("SELECT id, symbol FROM securities WHERE symbol = ANY(%s) ORDER BY symbol", (args.only.split(","),))
        else:
            cur.execute("SELECT id, symbol FROM securities ORDER BY symbol")
        targets = cur.fetchall()
        cur.execute("INSERT INTO ingest_runs (source, status) VALUES ('nse_pledge', 'running') RETURNING id")
        run_id = cur.fetchone()[0]
        conn.commit()

        s = new_session()
        stats = {"symbols": len(targets), "written": 0, "no_filing": 0, "no_promoter_pledge_field": 0, "cached": 0}
        try:
            for sid, sym in targets:
                path = os.path.join(CACHE, f"{sym}.json")
                if os.path.exists(path) and json.load(open(path))["run_date"] == today:
                    doc = json.load(open(path))
                    stats["cached"] += 1
                else:
                    try:
                        filing = latest_filing(s, sym)
                        if filing is None:
                            doc = {"symbol": sym, "run_date": today, "status": "no_filing"}
                        else:
                            xml = get(s, filing["xbrl"], referer="https://www.nseindia.com/").text
                            pct = pledge_from_xbrl(xml)
                            doc = {"symbol": sym, "run_date": today,
                                   "status": "ok" if pct is not None else "no_promoter_pledge_field",
                                   "as_of": dt.datetime.strptime(filing["date"], "%d-%b-%Y").date().isoformat(),
                                   "pledged_pct": pct, "filing_url": filing["xbrl"], "xml_sha256": hashlib.sha256(xml.encode()).hexdigest()}
                    except Blocked as e:
                        print(f"STOP at {sym}: {e}. Not retrying.")
                        break
                    except requests.RequestException as e:
                        doc = {"symbol": sym, "run_date": today, "status": "error", "error": str(e)[:200]}
                    json.dump(doc, open(path, "w"), indent=1)
                    time.sleep(args.sleep)

                if doc["status"] == "ok":
                    cur.execute("""INSERT INTO raw_payloads (ingest_run_id, security_id, source, fetched_at, payload, payload_sha256)
                                   VALUES (%s, %s, 'nse_pledge', now(), %s, %s) RETURNING id""",
                                (run_id, sid, Jsonb(doc), hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()))
                    raw_id = cur.fetchone()[0]
                    cur.execute("""INSERT INTO pledge_disclosures (security_id, as_of_date, pledged_pct, filing_url, raw_payload_id)
                                   VALUES (%s, %s, %s, %s, %s)
                                   ON CONFLICT (security_id, as_of_date) DO UPDATE SET pledged_pct = EXCLUDED.pledged_pct,
                                       filing_url = EXCLUDED.filing_url, raw_payload_id = EXCLUDED.raw_payload_id, fetched_at = now()""",
                                (sid, doc["as_of"], doc["pledged_pct"], doc["filing_url"], raw_id))
                    stats["written"] += 1
                elif doc["status"] == "no_filing":
                    stats["no_filing"] += 1
                elif doc["status"] == "no_promoter_pledge_field":
                    stats["no_promoter_pledge_field"] += 1
                if (stats["written"] + stats["no_filing"] + stats["no_promoter_pledge_field"]) % 50 == 0:
                    conn.commit()
                    print(stats, flush=True)
        finally:
            cur.execute("UPDATE ingest_runs SET status='ok', finished_at=now(), rows_received=%s, rows_accepted=%s WHERE id=%s",
                        (stats["symbols"], stats["written"], run_id))
            conn.commit()
        print("done", stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
