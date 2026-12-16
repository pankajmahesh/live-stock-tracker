"""Extract every stored screener.in company page into one JSON file per stock (data/screener_json/).

Reads screener_pages (page_html, latest day) from PostgreSQL. No Chrome needed.
Each JSON has: headline ratios (top-ratios block) and each section table:
quarters, profit-loss, balance-sheet, cash-flow, ratios, shareholding.
Usage: ./venv/bin/python db/extract_screener_json.py
"""
import json
import os
import sys

import psycopg
from bs4 import BeautifulSoup

from dbconfig import TARGET
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "screener_json")
SECTIONS = ["quarters", "profit-loss", "balance-sheet", "cash-flow", "ratios", "shareholding"]


def clean(text):
    return " ".join(text.split())


def section_table(soup, sec_id):
    sec = soup.find(id=sec_id)
    if sec is None:
        return None
    table = sec.find("table")
    if table is None:
        return None
    headers = [clean(th.get_text()) for th in table.find("thead").find_all("th")] if table.find("thead") else []
    rows = {}
    for tr in table.find("tbody").find_all("tr") if table.find("tbody") else table.find_all("tr"):
        cells = [clean(td.get_text()) for td in tr.find_all(["td", "th"])]
        if not cells:
            continue
        label, values = cells[0], cells[1:]
        rows[label] = dict(zip(headers[1:], values)) if headers else values
    return {"headers": headers[1:] if headers else [], "rows": rows}


def headline(soup):
    ul = soup.find(id="top-ratios")
    if ul is None:
        return {}
    out = {}
    for li in ul.find_all("li"):
        name = li.find(class_="name")
        if name is None:
            continue
        value = clean(li.get_text(" ").replace(clean(name.get_text()), "", 1))
        out[clean(name.get_text())] = value
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    counts = {"files": 0, "with_sections": 0}
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.symbol, p.as_of_date, p.url, p.page_html FROM screener_pages p
                       JOIN securities s ON s.id = p.security_id
                       WHERE p.as_of_date = (SELECT MAX(as_of_date) FROM screener_pages WHERE security_id = p.security_id)
                       ORDER BY s.symbol""")
        for sym, as_of, url, html in cur.fetchall():
            soup = BeautifulSoup(html, "html.parser")
            doc = {"symbol": sym, "as_of_date": as_of.isoformat(), "url": url,
                   "headline": headline(soup), "sections": {}}
            for sec in SECTIONS:
                doc["sections"][sec] = section_table(soup, sec)
            if any(doc["sections"].values()):
                counts["with_sections"] += 1
            with open(os.path.join(OUT, f"{sym}.json"), "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=1)
            counts["files"] += 1
    print(counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
