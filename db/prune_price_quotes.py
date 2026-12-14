"""Delete intraday price quotes older than a retention window. Daily closes live in prices_daily and are not touched.

Dry run by default: prints what would be deleted. Pass --apply to delete, in batches, each batch committed.
Usage:
    ./venv/bin/python db/prune_price_quotes.py                 # dry run, keep 30 days
    ./venv/bin/python db/prune_price_quotes.py --apply --days 30
"""
import argparse
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dbconfig import TARGET  # noqa: E402

BATCH = 100_000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    with psycopg.connect(TARGET, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM price_quotes WHERE quoted_at < now() - make_interval(days => %s)", (args.days,))
        old = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM price_quotes")
        total = cur.fetchone()[0]
        print(f"price_quotes: {total} rows, {old} older than {args.days} days")
        if not args.apply:
            print("dry run: nothing deleted. Re-run with --apply to delete.")
            return 0
        deleted = 0
        while True:
            cur.execute("""WITH d AS (DELETE FROM price_quotes WHERE ctid IN (
                               SELECT ctid FROM price_quotes WHERE quoted_at < now() - make_interval(days => %s) LIMIT %s)
                           RETURNING 1) SELECT COUNT(*) FROM d""", (args.days, BATCH))
            n = cur.fetchone()[0]
            deleted += n
            print(f"deleted {deleted} so far", flush=True)
            if n == 0:
                break
    print(f"done: deleted {deleted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
