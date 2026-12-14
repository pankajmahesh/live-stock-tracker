"""Parse the peer comparison section of each stored Screener company page into company_peers.

Reads the latest stored page per stock (no Chrome). Columns are matched by their header text.
Usage: ./venv/bin/python db/build_company_peers.py
"""
import html as htmllib
import re

import psycopg

from dbconfig import TARGET
SECTION = re.compile(r'<section id="peers".*?</section>', re.S)
def column_key(header):
    """Map a peer-table header to a metric. Headers changed wording over time (e.g. "p/e" became
    "P/E Price to Earning"), so match on keywords. Order matters: "profit var" before "profit growth"."""
    h = header.lower()
    if "company" in h or h.startswith("name"):
        return "name"
    if "cmp" in h:
        return "cmp"
    if "mar cap" in h:
        return "mcap_cr"
    if "ind pe" in h:
        return "ind_pe"
    if h.startswith("p/e"):
        return "pe"
    if h.startswith("roe"):
        return "roe_pct"
    if h.startswith("peg"):
        return "peg"
    if "profit var" in h:
        return "profit_var_3y_pct"
    if "eps var" in h:
        return "eps_var_3y_pct"
    if "eps 12m" in h:
        return "eps_12m"
    if "profit growth" in h:
        return "profit_growth_pct"
    return None


def clean(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def num(s):
    s = re.sub(r"[^\d.\-]", "", s or "")
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def parse_peers(page):
    m = SECTION.search(page)
    if not m:
        return []
    t = m.group(0)
    headers = [clean(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)]
    keys = [column_key(h) for h in headers]
    idx = {k: i for i, k in enumerate(keys) if k and k != "name"}
    name_col = keys.index("name") if "name" in keys else 0
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)[1:]:
        cells_html = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells_html) < 3 or name_col >= len(cells_html):
            continue
        link = re.search(r'href="/company/([^/"]+)/', cells_html[name_col])
        if not link:  # median and blank rows carry no company link
            continue
        cells = [clean(c) for c in cells_html]
        # Rank is the row's place among the company rows, so it does not depend on a rank column.
        rec = {"rank": len(out) + 1, "name": cells[name_col], "sid": link.group(1)}
        for key, col in idx.items():
            rec[key] = num(cells[col]) if col < len(cells) else None
        out.append(rec)
    return out


def main():
    conn = psycopg.connect(TARGET)
    cur = conn.cursor()
    # Every captured page, not only the latest: rows are kept per capture date (source_as_of).
    cur.execute("SELECT p.security_id, p.page_html, p.as_of_date FROM screener_pages p ORDER BY p.as_of_date")
    rows, with_peers = [], 0
    for sid, page, as_of in cur.fetchall():
        peers = parse_peers(page)
        if peers:
            with_peers += 1
        for r in peers:
            rows.append((sid, r["rank"], r["name"], r["sid"], r.get("cmp"), r.get("mcap_cr"), r.get("ind_pe"),
                         r.get("pe"), r.get("roe_pct"), r.get("peg"), r.get("profit_growth_pct"),
                         r.get("eps_12m"), r.get("eps_var_3y_pct"), r.get("profit_var_3y_pct"), as_of))
    cur.executemany("""INSERT INTO company_peers (security_id, peer_rank, peer_name, peer_screener_id, cmp, mcap_cr,
                         ind_pe, pe, roe_pct, peg, profit_growth_pct, eps_12m, eps_var_3y_pct, profit_var_3y_pct, source_as_of)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (security_id, peer_rank, source_as_of) DO UPDATE SET peer_name=EXCLUDED.peer_name,
                         peer_screener_id=EXCLUDED.peer_screener_id, cmp=EXCLUDED.cmp, mcap_cr=EXCLUDED.mcap_cr,
                         ind_pe=EXCLUDED.ind_pe, pe=EXCLUDED.pe, roe_pct=EXCLUDED.roe_pct, peg=EXCLUDED.peg,
                         profit_growth_pct=EXCLUDED.profit_growth_pct, eps_12m=EXCLUDED.eps_12m,
                         eps_var_3y_pct=EXCLUDED.eps_var_3y_pct, profit_var_3y_pct=EXCLUDED.profit_var_3y_pct,
                         source_as_of=EXCLUDED.source_as_of""", rows)
    conn.commit()
    cur.execute("SELECT COUNT(*), COUNT(DISTINCT security_id) FROM company_peers")
    n, ns = cur.fetchone()
    print(f"stocks with a peers section: {with_peers}; stored {len(rows)} rows for {ns} companies (table total {n})")
    conn.close()


if __name__ == "__main__":
    main()
