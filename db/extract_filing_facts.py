"""Extract US and export facts from filing text with the local model, and verify every fact against its quote.

The model is only the reader. A fact is stored as verified only when:
  1. the quote appears word-for-word in the filing text (whitespace is normalised), and
  2. every number in the stated value appears in that quote.
Anything else is stored with verified = false and the reason, so it can be reviewed, never silently used.

Reads the filing text for a symbol from the filing_texts table.
Usage:
    ./venv/bin/python db/extract_filing_facts.py INDIAGLYCO
    ./venv/bin/python db/extract_filing_facts.py --dry-run INDIAGLYCO   (prints facts, writes nothing)
"""
import json
import re
import sys
from pathlib import Path

import psycopg
import requests

from dbconfig import TARGET

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:7b"
BANK_MODE = False  # set True for financial companies (see main)
NUM_CTX = 8192
WINDOW = 3000  # characters per window sent to the model
KEYWORDS = re.compile(r"(united states|\busa\b|\bus\b|north america|outside india|overseas|export|tariff|"
                      r"customer|distributor|dealer|geograph)", re.I)
FACT_TYPES = ["us_share", "export_share", "customer_concentration", "tariff_comment",
              "capital_adequacy_ratio", "provision_coverage_ratio", "net_interest_margin", "loan_growth_pct", "net_npa_pct"]

PROMPT_BANK = """You read an extract from an Indian bank's or NBFC's annual report.
Find these facts, each as a percentage unless stated: capital adequacy ratio ("capital_adequacy_ratio"), provision coverage ratio ("provision_coverage_ratio"), net interest margin ("net_interest_margin"), year-on-year loan or advances growth ("loan_growth_pct"), and net NPA ratio ("net_npa_pct").
Return ONLY a JSON list. Each item: {"fact_type": one of those five names, "value": the figure with its % sign, "period": e.g. FY26, "quote": a sentence copied EXACTLY from the text that contains the value}.
Copy quotes exactly. Do not invent figures. If the text has no such fact, return [].

TEXT:
"""

PROMPT = """You read an extract from an Indian company's annual report or filing.
Find facts about: US or North America revenue share ("us_share"), export or overseas revenue share ("export_share"),
customer concentration ("customer_concentration"), and management comments on US tariffs ("tariff_comment").

Return ONLY a JSON list. Each item:
  {"fact_type": one of the four names above, "value": the figure or short statement, "period": e.g. FY26,
   "quote": a sentence copied EXACTLY, character for character, from the text below that contains the value}
Rules: copy the quote exactly. Do not invent figures. If the text has no such fact, return [].

TEXT:
"""


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def windows(text: str):
    """Yield (offset, window) for chunks that mention a relevant keyword, so most of the filing is never sent."""
    step = WINDOW // 2
    for start in range(0, len(text), step):
        chunk = text[start:start + WINDOW]
        if KEYWORDS.search(chunk):
            yield start, chunk


def ask(window: str) -> list:
    r = requests.post(OLLAMA_URL, json={
        "model": MODEL,
        "prompt": (PROMPT_BANK if BANK_MODE else PROMPT) + window,
        "stream": False,
        "format": "json",
        "options": {"num_ctx": NUM_CTX, "temperature": 0},
    }, timeout=300)
    r.raise_for_status()
    raw = r.json().get("response", "[]")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        # a single fact, or a wrapper such as {"facts": [...]}
        inner = next((v for v in data.values() if isinstance(v, list)), None)
        return inner if inner is not None else [data]
    return data if isinstance(data, list) else []


def verify(fact: dict, text_norm: str):
    """Return (verified, reason)."""
    if fact.get("fact_type") not in FACT_TYPES:
        return False, "unknown fact type"
    quote = norm(str(fact.get("quote") or ""))
    if len(quote) < 15:
        return False, "quote missing or too short"
    if quote not in text_norm:
        return False, "quote not found in filing text"
    value = str(fact.get("value") or "")
    numbers = re.findall(r"\d+(?:\.\d+)?", value)
    if numbers and not all(n in quote for n in numbers):
        return False, "value numbers not in quote"
    if fact.get("fact_type") in ("us_share", "export_share", "capital_adequacy_ratio", "provision_coverage_ratio", "net_interest_margin", "loan_growth_pct", "net_npa_pct") and "%" not in value and "%" not in quote:
        return False, "amount, not a percentage share"
    return True, ""


def extract(symbol: str, filing: str, text: str, dry_run: bool) -> int:
    text_norm = norm(text)
    facts = []
    seen = set()
    for offset, window in windows(text):
        for fact in ask(window):
            key = (fact.get("fact_type"), norm(str(fact.get("quote") or "")))
            if key in seen:
                continue
            seen.add(key)
            ok, reason = verify(fact, text_norm)
            facts.append((fact, ok, reason, offset))
    if dry_run:
        for fact, ok, reason, offset in facts:
            print(f"[{'OK ' if ok else 'NO '}] {fact.get('fact_type')}: {fact.get('value')} ({fact.get('period')}) "
                  f"{'' if ok else '- ' + reason}")
        return len(facts)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM filing_facts WHERE symbol = %s AND filing = %s", (symbol, filing))
        for fact, ok, reason, offset in facts:
            cur.execute("""INSERT INTO filing_facts (symbol, filing, fact_type, value, period, quote, char_offset,
                               verified, reason, model)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                        (symbol, filing, str(fact.get("fact_type") or "unknown"), str(fact.get("value") or ""),
                         str(fact.get("period") or ""), str(fact.get("quote") or ""), offset, ok, reason, MODEL))
        conn.commit()
    return sum(1 for f in facts if f[1])


def main(argv: list[str]) -> None:
    dry = "--dry-run" in argv
    argv = [a for a in argv if a not in ("--dry-run", "--bank")]
    symbol = argv[0].upper()
    global BANK_MODE
    BANK_MODE = "--bank" in argv
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT filing, text FROM filing_texts WHERE symbol = %s ORDER BY filing", (symbol,))
        docs = cur.fetchall()
    if not docs:
        raise SystemExit(f"no filing text stored for {symbol}; load it into filing_texts first")
    for filing, text in docs:
        n = extract(symbol, filing, text, dry)
        print(f"{symbol} {filing}: {n} verified fact(s)" + (" (dry run)" if dry else ""), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
