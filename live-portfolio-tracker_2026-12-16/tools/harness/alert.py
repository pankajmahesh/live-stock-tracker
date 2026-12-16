"""Send a Telegram alert when the harness finds a FAIL.

Reads TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID from the environment or the project .env file.
Only check names and counts are sent. Returns False instead of raising, so a failed alert never hides the report.
"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _settings() -> dict:
    values = {k: os.environ[k] for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if os.environ.get(k)}
    env_file = ROOT / ".env"
    if env_file.exists() and len(values) < 2:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, val = line.partition("=")
                key = key.strip()
                if key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") and key not in values:
                    values[key] = val.strip().strip('"').strip("'")
    return values


def send_alert(text: str) -> bool:
    cfg = _settings()
    if "TELEGRAM_BOT_TOKEN" not in cfg or "TELEGRAM_CHAT_ID" not in cfg:
        print("telegram alert skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set")
        return False
    url = f"https://api.telegram.org/bot{cfg['TELEGRAM_BOT_TOKEN']}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": cfg["TELEGRAM_CHAT_ID"], "text": text[:3900]}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=15) as resp:
            return bool(json.loads(resp.read()).get("ok"))
    except Exception as e:
        print(f"telegram alert failed: {type(e).__name__}")
        return False
