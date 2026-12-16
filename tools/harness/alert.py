"""Send a Telegram alert for harness failures without exposing credentials."""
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
                key, _, value = line.partition("=")
                if key.strip() in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") and key.strip() not in values:
                    values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def send_alert(text: str) -> bool:
    cfg = _settings()
    if not {"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"} <= cfg.keys():
        print("telegram alert skipped: credentials not configured")
        return False
    url = f"https://api.telegram.org/bot{cfg['TELEGRAM_BOT_TOKEN']}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": cfg["TELEGRAM_CHAT_ID"], "text": text[:3900]}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=15) as response:
            return bool(json.loads(response.read()).get("ok"))
    except Exception as exc:
        print(f"telegram alert failed: {type(exc).__name__}")
        return False
