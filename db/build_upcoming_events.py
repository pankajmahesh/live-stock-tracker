"""Extract upcoming results (board meeting) dates and dividend record dates from company_events.

Scans announcements of the last 45 days, parses dates in several formats (19.10.2026, 19 October 2026,
October 14, 2026, 14th Oct 2026), keeps plausible dates (90 days back to 120 days ahead) and
rebuilds upcoming_events. For results, the most recent announcement per stock wins (reschedules).

Usage: ./venv/bin/python db/build_upcoming_events.py
"""
import datetime as dt
import re
from collections import Counter

import psycopg

from dbconfig import TARGET
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE_RES = [
    # 19.10.2026, 19/10/2026, 19-10-2026
    (re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"), lambda m: (int(m[3]), int(m[2]), int(m[1]))),
    # 19 October 2026, 14th Oct, 2026 (year optional)
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s,-]+" + MON + r"\.?(?:[\s,-]+(\d{4}))?\b", re.I),
     lambda m: (int(m[3]) if m[3] else None, MONTHS[m[2][:3].lower()], int(m[1]))),
    # October 14, 2026 / Oct 14th 2026 (year optional)
    (re.compile(r"\b" + MON + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{4}))?\b", re.I),
     lambda m: (int(m[3]) if m[3] else None, MONTHS[m[1][:3].lower()], int(m[2]))),
]
MEET = re.compile(r"board\s+(?:meeting|meets?|to\s+meet)|meeting\s+of\s+the\s+board", re.I)
RESULTS = re.compile(r"results|financial\s+statements|earnings", re.I)
DONE = re.compile(r"\boutcome\b|\bheld\s+on\b(?!.*to\s+be)|\bapproved\b(?!.*\bto\s+approve)|\bapproves\b", re.I)
AMOUNT = re.compile(r"(?:₹|Rs\.?|INR)\s?\d[\d,]*(?:\.\d+)?(?:\s*(?:per\s+share|/\s*share|per\s+equity\s+share))?", re.I)
NOT_DIV = re.compile(r"split|sub-?\s?division|bonus|buyback|rights\s+issue", re.I)


def dates_in(text, ref):
    """All (position, date) found in text. Missing years take ref's year (rolled forward if far in the past)."""
    found = []
    for rx, conv in DATE_RES:
        for m in rx.finditer(text):
            y, mo, d = conv(m)
            guessed = y is None
            y = y or ref.year
            try:
                day = dt.date(y, mo, d)
            except ValueError:
                continue
            if guessed and day < ref - dt.timedelta(days=90):
                day = day.replace(year=day.year + 1)
            found.append((m.start(), m.end(), day))
    found.sort()
    out, last_end = [], -1
    for s, e, day in found:  # drop overlaps of the same text span
        if s >= last_end:
            out.append((s, day))
            last_end = e
    return out


def meeting_date(title, detail, ref):
    """Board meeting date for a results intimation, or None."""
    text = f"{title} {detail}"
    if not (MEET.search(text) and RESULTS.search(text)):
        return None
    if DONE.search(detail) and not re.search(r"\bto\s+(?:approve|consider)|\bmeets?\b|\bwill\b", detail, re.I):
        return None
    if re.search(r"\boutcome\b", title, re.I):
        return None
    ds = dates_in(detail, ref)
    for pos, day in ds:  # prefer the date right after "meet(s)/meeting ... on"
        if re.search(r"(?:meets?|meeting|held)\s+(?:to\s+be\s+held\s+)?(?:on|for)\s*$", detail[max(0, pos - 30):pos], re.I):
            return day
    if ds and not re.search(r"record\s+date", detail, re.I):
        return ds[0][1]
    td = dates_in(title, ref)
    return td[0][1] if td else None


def dividend_record(title, detail, ref):
    """(record_date, amount_text) for a dividend announcement, or None."""
    text = f"{title} {detail}"
    if not re.search(r"dividend", text, re.I) or NOT_DIV.search(text):
        return None
    m = re.search(r"record\s+date[^.;]{0,40}?(?=\d|" + MON + r")", detail, re.I)
    if not m:
        return None
    ds = [x for x in dates_in(detail, ref) if x[0] >= m.end() - 1]
    if not ds:
        return None
    am = AMOUNT.search(detail)
    return ds[0][1], (am.group(0).strip().replace("Rs.", "₹").replace("Rs ", "₹").replace("Rs", "₹") if am else None)


def main():
    today = dt.date.today()
    lo, hi = today - dt.timedelta(days=90), today + dt.timedelta(days=120)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT security_id, event_time, title, COALESCE(detail, ''), link FROM company_events
                       WHERE event_time > now() - interval '45 days' ORDER BY event_time""")
        rows = cur.fetchall()
        res, div = {}, {}
        for sid, t, title, detail, link in rows:
            ref = t.date()
            d = meeting_date(title, detail, ref)
            if d and lo <= d <= hi:
                res[sid] = (d, title, t, link, None)  # later announcements overwrite earlier ones
            r = dividend_record(title, detail, ref)
            if r and lo <= r[0] <= hi:
                div[(sid, r[0])] = (title, t, link, r[1])
        out = [(sid, "results", v[0], v[1], v[2], v[3], None) for sid, v in res.items()]
        out += [(sid, "dividend_record", d, v[0], v[1], v[2], v[3]) for (sid, d), v in div.items()]
        cur.execute("DELETE FROM upcoming_events")
        cur.executemany("""INSERT INTO upcoming_events
            (security_id, event_type, event_date, source_title, source_time, link, amount_text)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (security_id, event_type, event_date) DO UPDATE SET
              source_title = EXCLUDED.source_title, source_time = EXCLUDED.source_time,
              link = EXCLUDED.link, amount_text = EXCLUDED.amount_text""", out)
        conn.commit()
        c = Counter(o[1] for o in out)
        up = Counter(o[1] for o in out if o[2] >= today)
        print(f"scanned {len(rows)} announcements")
        for k in ("results", "dividend_record"):
            print(f"{k}: {c[k]} stored, {up[k]} on or after {today}")


if __name__ == "__main__":
    main()
