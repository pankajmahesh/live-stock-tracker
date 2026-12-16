"""Build company_peer_summary from company_peers. The company's own row is matched by its Screener ID.
Usage: ./venv/bin/python db/build_peer_summary.py
"""
import statistics

import psycopg

from dbconfig import TARGET


def rank(values, higher_is_better):
    """Dense rank for each key (1 = best). Keys with no value get None."""
    present = sorted([(v, k) for k, v in values.items() if v is not None], reverse=higher_is_better)
    out, pos = {}, 0
    for i, (v, k) in enumerate(present, 1):
        out[k] = i
    return out


def main():
    conn = psycopg.connect(TARGET)
    cur = conn.cursor()
    cur.execute("""SELECT p.security_id, p.peer_screener_id, s.symbol, p.peer_rank, p.pe, p.roe_pct, p.mcap_cr
                   FROM company_peers p JOIN securities s ON s.id = p.security_id
                   WHERE p.source_as_of = (SELECT MAX(x.source_as_of) FROM company_peers x WHERE x.security_id = p.security_id)""")
    groups = {}
    for sid, peer_id, own_id, rnk, pe, roe, mcap in cur.fetchall():
        groups.setdefault(sid, []).append({"peer_id": peer_id, "own_id": own_id, "rank": rnk,
                                           "pe": float(pe) if pe is not None else None,
                                           "roe": float(roe) if roe is not None else None,
                                           "mcap": float(mcap) if mcap is not None else None})
    # Current Screener layouts do not list the company in its own peer table, so its own P/E, ROE and
    # market cap come from the latest Screener ratios row.
    cur.execute("""SELECT DISTINCT ON (security_id) security_id, stock_pe, roe_pct, market_cap_cr
                   FROM screener_top_ratios ORDER BY security_id, as_of_date DESC""")
    own_ratios = {sid: (float(pe) if pe is not None else None, float(roe) if roe is not None else None,
                        float(mc) if mc is not None else None) for sid, pe, roe, mc in cur.fetchall()}
    rows = []
    for sid, members in groups.items():
        own = next((m for m in members if m["own_id"] and m["peer_id"] == m["own_id"]), None)
        if own is None and sid in own_ratios:
            pe, roe, mc = own_ratios[sid]
            own = {"peer_id": None, "own_id": None, "rank": None, "pe": pe, "roe": roe, "mcap": mc}
            members = members + [own]
        if own is None:
            continue
        others = [m for m in members if m is not own]
        peer_pes = [m["pe"] for m in others if m["pe"] is not None]
        median_pe = statistics.median(peer_pes) if peer_pes else None
        key = {id(m): m for m in members}
        pe_rank = rank({id(m): m["pe"] for m in members}, higher_is_better=False)
        roe_rank = rank({id(m): m["roe"] for m in members}, higher_is_better=True)
        mcap_rank = rank({id(m): m["mcap"] for m in members}, higher_is_better=True)
        disc = None
        if own["pe"] and median_pe:
            disc = round((own["pe"] / median_pe - 1) * 100, 2)
        rows.append((sid, len(others), median_pe and round(median_pe, 2), own["pe"], disc,
                     pe_rank.get(id(own)), own["roe"], own["mcap"], mcap_rank.get(id(own)),
                     roe_rank.get(id(own)), len(members)))
    cur.execute("DELETE FROM company_peer_summary")  # derived table: rebuild it whole, no stale rows
    cur.executemany("""INSERT INTO company_peer_summary (security_id, peer_count, peer_median_pe, pe, pe_vs_peer_median_pct,
                         pe_rank, roe_pct, mcap_cr, mcap_rank, roe_rank, group_size)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (security_id) DO UPDATE SET peer_count=EXCLUDED.peer_count,
                         peer_median_pe=EXCLUDED.peer_median_pe, pe=EXCLUDED.pe,
                         pe_vs_peer_median_pct=EXCLUDED.pe_vs_peer_median_pct, pe_rank=EXCLUDED.pe_rank,
                         roe_pct=EXCLUDED.roe_pct, mcap_cr=EXCLUDED.mcap_cr, mcap_rank=EXCLUDED.mcap_rank,
                         roe_rank=EXCLUDED.roe_rank, group_size=EXCLUDED.group_size, refreshed_at=now()""", rows)
    conn.commit()
    print(f"peer summary rows: {len(rows)} (companies matched to their own peer row)")
    conn.close()


if __name__ == "__main__":
    main()
