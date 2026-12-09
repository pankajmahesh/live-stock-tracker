#!/usr/bin/env python3
"""EC2 resource guard and database-backup verifier.

Run by ``live-stock-tracker-self-heal.timer`` every five minutes.  It is
deliberately conservative: it can restart an unhealthy API and trim only
disposable OS cache/log files.  It never deletes application data or database
tables.  PostgreSQL remains primary; GoDaddy MySQL is checked as the remote
database mirror.
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import mysql.connector
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[1]
ENV = dotenv_values(ROOT / ".env")
STATUS = ROOT / "data" / "health" / "self_heal_status.json"
BACKUPS = ROOT / "backups" / "schema"
DB_NAME = ENV.get("PG_DATABASE", "portfolio_tracker")
WATCHED_TABLES = ("securities", "price_quotes", "stock_final", "ollama_conviction")


def run(*args: str) -> tuple[int, str]:
    completed = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return completed.returncode, completed.stdout.strip()


def api_healthy() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=8) as response:
            return response.status == 200
    except Exception:
        return False


def pg_counts() -> dict[str, int]:
    # The timer runs as root so it can restart the API.  PostgreSQL local peer
    # auth deliberately rejects root, therefore query through its service user.
    query = " UNION ALL ".join(
        f"SELECT '{table}', COUNT(*) FROM \"{table}\"" for table in WATCHED_TABLES
    )
    code, output = run("sudo", "-u", "postgres", "psql", "-d", DB_NAME, "-At", "-F", "|", "-c", query)
    if code:
        raise RuntimeError(output)
    return {
        name: int(count)
        for name, count in (line.split("|", 1) for line in output.splitlines() if "|" in line)
    }


def mysql_counts() -> dict[str, int]:
    required = ("MYSQL_HOST", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD")
    if not all(ENV.get(key) for key in required):
        raise RuntimeError("MySQL mirror is not configured")
    with mysql.connector.connect(
        host=ENV["MYSQL_HOST"], port=int(ENV.get("MYSQL_PORT") or 3306),
        user=ENV["MYSQL_USER"], password=ENV["MYSQL_PASSWORD"], database=ENV["MYSQL_DATABASE"],
        connection_timeout=15,
    ) as conn, conn.cursor() as cur:
        counts = {}
        for table in WATCHED_TABLES:
            cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            counts[table] = cur.fetchone()[0]
        return counts


def write_schema_backup() -> str:
    """Store a compact, local schema checkpoint; retain the latest 14 copies."""
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    target = BACKUPS / f"portfolio-schema-{stamp}.sql.gz"
    if target.exists():
        return "existing"
    temporary = target.with_suffix(".tmp")
    command = ["sudo", "-u", "postgres", "pg_dump", "--schema-only", "--no-owner", DB_NAME]
    with gzip.open(temporary, "wb") as output:
        result = subprocess.run(command, stdout=output, stderr=subprocess.PIPE, check=False)
    if result.returncode:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    temporary.replace(target)
    cutoff = datetime.now(UTC) - timedelta(days=14)
    for item in BACKUPS.glob("portfolio-schema-*.sql.gz"):
        if datetime.fromtimestamp(item.stat().st_mtime, UTC) < cutoff:
            item.unlink()
    return str(target.relative_to(ROOT))


def cleanup_disposable_files(disk_percent: int) -> list[str]:
    """Free only OS-created cache/log data, and only under real disk pressure."""
    actions: list[str] = []
    if disk_percent < 85:
        return actions
    code, _ = run("journalctl", "--vacuum-size=200M")
    if code == 0:
        actions.append("trimmed_system_journal")
    code, _ = run("dnf", "clean", "all")
    if code == 0:
        actions.append("cleared_dnf_cache")
    return actions


def main() -> int:
    disk = shutil.disk_usage("/")
    disk_percent = round(disk.used / disk.total * 100, 1)
    mem_available_kib = next(
        int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemAvailable:")
    )
    report: dict[str, object] = {
        "checked_at": datetime.now(UTC).isoformat(),
        "disk": {"percent_used": disk_percent, "free_bytes": disk.free},
        "memory_available_bytes": mem_available_kib * 1024,
        "actions": cleanup_disposable_files(disk_percent),
        "api": "healthy" if api_healthy() else "restarted",
    }
    if report["api"] == "restarted":
        code, output = run("systemctl", "restart", "live-stock-tracker")
        report["restart_result"] = "ok" if code == 0 else output[-500:]
        time.sleep(4)
        report["api"] = "healthy" if api_healthy() else "unhealthy"

    try:
        pg = pg_counts()
        my = mysql_counts()
        report["postgres_rows"] = pg
        report["mysql_rows"] = my
        report["mirror"] = "current" if pg == my else "behind"
    except Exception as exc:
        report["mirror"] = "unavailable"
        report["mirror_error"] = str(exc)

    try:
        report["schema_backup"] = write_schema_backup()
    except Exception as exc:
        report["schema_backup_error"] = str(exc)

    STATUS.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATUS.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n")
    temporary.replace(STATUS)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["api"] == "healthy" else 1


if __name__ == "__main__":
    raise SystemExit(main())
