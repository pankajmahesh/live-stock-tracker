"""Rebuild the final table and run the steps that fill it, in the required order, then rescore.
Order matters: build_final resets the table, so fills must run after it.
Usage: python db/refresh_final.py
"""
import subprocess
import sys

STEPS = [
    ["db/build_final.py"],
    ["db/fill_missing.py"],
    ["db/extract_total_debt.py"],
    ["db/set_data_status.py"],
    ["db/score_conviction.py"],
]

for step in STEPS:
    print(f"== {step[0]}", flush=True)
    rc = subprocess.call([sys.executable, *step])
    if rc != 0:
        print(f"STOP: {step[0]} failed with exit code {rc}")
        sys.exit(rc)
print("done")
