"""Load announcements from the stored Screener pages into company_events.

Reads the 'announcements feed' items on each latest page: title, time, detail and the filing link.
Re-running is safe (upsert on security, time and title).
Usage: ./venv/bin/python db/build_company_events.py
"""
import html as htmllib
import re

import psycopg

from dbconfig import TARGET
ITEM = re.compile(r'<li class="overflow-wrap-anywhere">\s*<a href="([^"]*)"[^>]*>\s*(.*?)</a>\s*</li>', re.S)
TITLE_DETAIL = re.compile(r'^\s*(.*?)\s*(?:<div[^>]*>\s*<time datetime="([^"]+)">[^<]*</time>\s*-\s*(.*?)</div>)?\s*$', re.S)


def parse_items(page: str):
    for link, body in ITEM.findall(page):
        m = re.search(r'<time datetime="([^"]+)">', body)
        if not m:
            continue
        title = htmllib.unescape(re.sub(r"<[^>]+>", " ", body.split("<div")[0])).strip()
        title = re.sub(r"\s+", " ", title)
        detail_m = re.search(r'</time>\s*-\s*(.*?)</div>', body, re.S)
        detail = htmllib.unescape(re.sub(r"<[^>]+>", " ", detail_m.group(1))).strip() if detail_m else None
        if detail:
            detail = re.sub(r"\s+", " ", detail)
        yield {"title": title[:300], "time": m.group(1), "detail": detail, "link": htmllib.unescape(link)}


def main():
    conn = psycopg.connect(TARGET)
    cur = conn.cursor()
    cur.execute("""SELECT DISTINCT ON (p.security_id) p.security_id, p.page_html, p.as_of_date
                   FROM screener_pages p ORDER BY p.security_id, p.as_of_date DESC""")
    rows = []
    for sid, page, as_of in cur.fetchall():
        for ev in parse_items(page):
            rows.append((sid, ev["time"], ev["title"], ev["detail"], ev["link"], as_of))
    cur.executemany("""INSERT INTO company_events (security_id, event_time, title, detail, link, source_as_of)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (security_id, event_time, title) DO UPDATE SET
                         detail = EXCLUDED.detail, link = EXCLUDED.link, source_as_of = EXCLUDED.source_as_of""", rows)
    conn.commit()
    cur.execute("SELECT COUNT(*), COUNT(DISTINCT security_id), MIN(event_time)::date, MAX(event_time)::date FROM company_events")
    n, ns, lo, hi = cur.fetchone()
    print(f"parsed {len(rows)} items; table has {n} events for {ns} stocks, {lo} to {hi}")
    conn.close()


if __name__ == "__main__":
    main()
