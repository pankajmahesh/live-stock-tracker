"""Score the 50 highest-quality stocks with a candidate Ollama model, one at a time.

Writes only to ollama_model_compare. The live ollama_conviction table is read, never written.
Usage: ./venv/bin/python db/model_compare.py qwen3:8b [N]
"""
import asyncio
import sys

import psycopg

sys.path.insert(0, "assets")
from ollama_conviction_engine import analyze_stock_conviction  # noqa: E402
from pg_stocks import enrich_rows  # noqa: E402

from dbconfig import TARGET


def top_quality_symbols(n):
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""SELECT s.symbol FROM quality_scores q JOIN securities s ON s.id=q.security_id
                       WHERE q.model_version='quality_rules_v2' AND q.status='scored'
                       ORDER BY q.score DESC NULLS LAST, s.symbol LIMIT %s""", (n,))
        return [r[0] for r in cur.fetchall()]


async def main(model, n):
    symbols = top_quality_symbols(n)
    stocks = enrich_rows(symbols)
    # skip stocks this model has already scored successfully (avoids paying for the same call twice)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT symbol FROM ollama_model_compare WHERE model=%s AND status='success'", (model,))
        done_syms = {r[0] for r in cur.fetchall()}
    stocks = [st for st in stocks if st["symbol"] not in done_syms]
    print(f"{len(stocks)} stocks left to score for {model}", flush=True)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("SELECT s.symbol, o.conviction_score FROM ollama_conviction o JOIN securities s ON s.id=o.security_id")
        live = dict(cur.fetchall())
    done = ok = 0
    for st in stocks:
        try:
            r = await analyze_stock_conviction(
                st["symbol"], st.get("price") or 0, st.get("day_change") or 0,
                st.get("high_52w") or 0, st.get("low_52w") or 0, st.get("volume") or 0,
                st.get("market_cap"), model=model, fundamentals=st.get("fundamentals"), technicals=st.get("technicals"))
        except Exception as e:
            r = {"status": f"error: {e}"}
        status = r.get("status", "unknown")
        conv = r.get("conviction") if status == "success" else None
        with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO ollama_model_compare (symbol, model, conviction, trend, verdict, status, live_conviction)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (st["symbol"], model, conv, r.get("trend"), r.get("verdict"), status,
                         live.get(st["symbol"])))
            conn.commit()
        done += 1
        ok += status == "success"
        print(f"{done}/{len(stocks)} {st['symbol']} {model} -> {conv} ({status})", flush=True)
    print(f"finished: {ok}/{done} successful", flush=True)


if __name__ == "__main__":
    model = sys.argv[1] if len(sys.argv) > 1 else "qwen3:8b"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    asyncio.run(main(model, n))
