"""Re-score with the current model and save a dated copy to quality_score_snapshots.

Run monthly (see crontab). Re-running on the same day adds nothing new.
Usage: ./venv/bin/python db/snapshot_quality_scores.py
"""
import subprocess
import sys
import os

import psycopg

from dbconfig import TARGET
MODEL = "quality_rules_v2"
HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    subprocess.run([sys.executable, os.path.join(HERE, "score_conviction.py")], check=True)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO quality_score_snapshots (model_version, as_of_date, security_id, status, score, components)
                       SELECT model_version, CURRENT_DATE, security_id, status, score, components
                       FROM quality_scores WHERE model_version = %s
                       ON CONFLICT DO NOTHING""", (MODEL,))
        print(f"snapshot rows added: {cur.rowcount}")
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
