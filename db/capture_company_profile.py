"""Capture the Screener "About" text per stock and classify its business segment.

Step 1 (default): read the About paragraph from each stock's latest stored Screener page into company_profile.
Step 2 (--classify): for rows with text but no segment, ask the local model for one segment from SEGMENTS.
Usage: ./venv/bin/python db/capture_company_profile.py [--classify] [--model mistral:7b]
"""
import argparse
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assets"))
from pg import pg_url  # noqa: E402

OLLAMA = "http://localhost:11434/api/generate"
ABOUT = re.compile(r'show-more-box about[^>]*><p>(.*?)</p>', re.S)
SEGMENTS = [
    "Banking", "NBFC & Lending", "Insurance", "Asset Management & Broking", "Information Technology",
    "Pharma & Healthcare", "Consumer Goods (FMCG)", "Retail & E-commerce", "Automobile & Auto Ancillaries",
    "Capital Goods & Engineering", "Power & Utilities", "Oil, Gas & Fuel", "Metals & Mining", "Chemicals",
    "Cement & Building Materials", "Real Estate", "Telecom & Media", "Textiles & Apparel",
    "Agriculture & Food Processing", "Logistics & Transport", "Hospitality & Travel", "Other",
]


def clean(raw: str) -> str:
    text = re.sub(r"<sup>.*?</sup>", "", raw, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def capture(conn) -> int:
    rows = conn.execute("""
        WITH lp AS (SELECT DISTINCT ON (security_id) security_id, as_of_date, page_html
                    FROM screener_pages ORDER BY security_id, as_of_date DESC)
        SELECT lp.security_id, lp.as_of_date, lp.page_html FROM lp""").fetchall()
    n = 0
    for sid, as_of, page in rows:
        m = ABOUT.search(page or "")
        text = clean(m.group(1)) if m else None
        if not text:
            continue
        conn.execute("""INSERT INTO company_profile (security_id, about_text, about_as_of, updated_at)
                        VALUES (%s, %s, %s, now())
                        ON CONFLICT (security_id) DO UPDATE SET about_text=EXCLUDED.about_text,
                          about_as_of=EXCLUDED.about_as_of, updated_at=now()""", (sid, text, as_of))
        n += 1
    conn.commit()
    return n


def ask_model(model: str, text: str) -> str:
    prompt = (
        "Classify this company's main business into exactly one segment from this list:\n"
        + "\n".join(f"- {s}" for s in SEGMENTS)
        + f"\n\nCompany description: {text}\n\n"
        'Answer only as JSON: {"segment": "<one name from the list>"}'
    )
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json",
                       "options": {"temperature": 0}}).encode()
    req = urllib.request.Request(OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.loads(json.loads(r.read())["response"])
    seg = str(out.get("segment", "")).strip()
    return seg if seg in SEGMENTS else "Other"


def classify(conn, model: str) -> int:
    rows = conn.execute("""SELECT security_id, about_text FROM company_profile
                           WHERE about_text IS NOT NULL AND business_segment IS NULL ORDER BY security_id""").fetchall()
    for i, (sid, text) in enumerate(rows, 1):
        seg = ask_model(model, text)
        conn.execute("""UPDATE company_profile SET business_segment=%s, segment_method=%s, updated_at=now()
                        WHERE security_id=%s""", (seg, f"ollama:{model}", sid))
        if i % 50 == 0:
            conn.commit()
            print(f"classified {i}/{len(rows)}", flush=True)
    conn.commit()
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--classify", action="store_true")
    ap.add_argument("--model", default="mistral:7b")
    a = ap.parse_args()
    with psycopg.connect(pg_url()) as conn:
        if a.classify:
            print("classified:", classify(conn, a.model))
        else:
            print("captured about text:", capture(conn))
