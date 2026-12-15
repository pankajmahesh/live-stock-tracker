"""Factual stock research through the configured Google Gemini API."""
from __future__ import annotations
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
logger = logging.getLogger(__name__)
ALLOWED_SIGNALS = {"BULLISH", "NEUTRAL", "BEARISH", "INSUFFICIENT_DATA"}

class GeminiAnalysisError(RuntimeError):
    pass

def _prompt(stock: dict[str, Any]) -> str:
    context = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in stock.items()}
    return """You are a conservative NSE equity research assistant. Use only the database facts in STOCK_CONTEXT. Do not use web knowledge, predict prices, or give personalized investment advice. Return exactly JSON with signal (BULLISH|NEUTRAL|BEARISH|INSUFFICIENT_DATA), confidence (0-100), summary (max 240 chars), strengths (max 3), risks (max 3), missing_data (max 3), and data_used (field names only).

STOCK_CONTEXT:
""" + json.dumps(context, default=str, ensure_ascii=False, separators=(",", ":"))

def analyze_stock_context(stock: dict[str, Any]) -> dict[str, Any]:
    symbol = str(stock.get("symbol", "")).strip().upper()
    api_key, model, api_base = os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_MODEL"), os.getenv("GEMINI_API_BASE")
    if not symbol:
        raise GeminiAnalysisError("Stock context must include a symbol")
    if not all((api_key, model, api_base)):
        raise GeminiAnalysisError("Gemini environment configuration is incomplete")
    url = f"{api_base.rstrip('/')}/models/{urllib.parse.quote(model, safe='.-_')}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": _prompt(stock)}]}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": 700, "responseMimeType": "application/json"}}).encode()
    try:
        request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = json.loads(response.read())
        payload = json.loads(raw["candidates"][0]["content"]["parts"][0]["text"])
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
        logger.exception("Gemini stock analysis failed for %s", symbol)
        raise GeminiAnalysisError("Gemini stock analysis request failed") from exc
    signal = str(payload.get("signal", "INSUFFICIENT_DATA")).upper()
    try:
        confidence = max(0, min(100, float(payload.get("confidence", 0))))
    except (TypeError, ValueError):
        confidence = 0
    def values(name: str) -> list[str]:
        value = payload.get(name, [])
        return [str(x)[:240] for x in value[:3]] if isinstance(value, list) else []
    return {"symbol": symbol, "signal": signal if signal in ALLOWED_SIGNALS else "INSUFFICIENT_DATA", "confidence": round(confidence, 1), "summary": str(payload.get("summary", ""))[:240], "strengths": values("strengths"), "risks": values("risks"), "missing_data": values("missing_data"), "data_used": values("data_used"), "model": model, "provider": "google-gemini"}
