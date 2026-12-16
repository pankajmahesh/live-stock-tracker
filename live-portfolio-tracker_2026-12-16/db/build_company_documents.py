"""Parse the Documents section of each stored Screener company page into company_documents.

Reads the latest stored page per stock (no Chrome needed). Each block is a sub-heading (h3) followed by
a list of links with a title and a source label.
Usage: ./venv/bin/python db/build_company_documents.py
"""
import html as htmllib
import re

import psycopg

from dbconfig import TARGET
SECTION = re.compile(r'<section id="documents".*?</section>', re.S)
BLOCK = re.compile(r'<h3>(.*?)</h3>(.*?)(?=<h3>|$)', re.S)
ITEM = re.compile(r'<li>\s*<a href="([^"]+)"[^>]*>(.*?)</a>(.*?)</li>', re.S)
YEAR = re.compile(r'(19|20)\d{2}')


def clean(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_documents(page):
    m = SECTION.search(page)
    if not m:
        return []
    out = []
    for head, body in BLOCK.findall(m.group(0)):
        doc_type = clean(head)
        for href, title_html, rest in ITEM.findall(body):
            title = clean(title_html)
            src = re.search(r'from\s+(\w+)', clean(rest))
            ym = YEAR.search(title)
            out.append((doc_type, title, int(ym.group(0)) if ym else None, htmllib.unescape(href),
                        src.group(1).lower() if src else None))
    return out


def main():
    conn = psycopg.connect(TARGET)
    cur = conn.cursor()
    # Every captured page, not only the latest: rows are kept per capture date (source_as_of).
    cur.execute("SELECT p.security_id, p.page_html, p.as_of_date FROM screener_pages p ORDER BY p.as_of_date")
    rows, with_docs = [], 0
    for sid, page, as_of in cur.fetchall():
        docs = parse_documents(page)
        if docs:
            with_docs += 1
        for doc_type, title, year, url, src in docs:
            rows.append((sid, doc_type, title, year, url, src, as_of))
    cur.executemany("""INSERT INTO company_documents (security_id, doc_type, title, doc_year, url, source, source_as_of)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (security_id, url, source_as_of) DO UPDATE SET title=EXCLUDED.title, doc_year=EXCLUDED.doc_year,
                         doc_type=EXCLUDED.doc_type, source=EXCLUDED.source, source_as_of=EXCLUDED.source_as_of""", rows)
    conn.commit()
    cur.execute("SELECT doc_type, COUNT(*), COUNT(DISTINCT security_id) FROM company_documents GROUP BY 1 ORDER BY 2 DESC")
    print(f"stocks with a Documents section: {with_docs}; parsed {len(rows)} documents")
    for dt_, n, ns in cur.fetchall():
        print(f"  {dt_}: {n} documents across {ns} stocks")
    conn.close()


if __name__ == "__main__":
    main()
