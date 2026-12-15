"""Factual stock research using Claude through Amazon Bedrock.

The caller supplies the database-derived context.  Claude is deliberately
restricted to that context: it produces a research assessment, not a price
target or an order instruction.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

logger = logging.getLogger(__name__)

ALLOWED_SIGNALS = {"BULLISH", "NEUTRAL", "BEARISH", "INSUFFICIENT_DATA"}


class BedrockAnalysisError(RuntimeError):
    """Raised when Bedrock cannot return a usable stock analysis."""


def _json_value(value: Any) -> Any:
    """Convert database values to prompt-safe JSON without changing meaning."""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _client():
    try:
        import boto3
    except ImportError as exc:  # pragma: no cover - deployment configuration
        raise BedrockAnalysisError("boto3 is not installed") from exc

    region = os.getenv("AWS_REGION")
    if not region:
        raise BedrockAnalysisError("AWS_REGION is not configured")
    return boto3.client("bedrock-runtime", region_name=region)


def _prompt(stock: dict[str, Any]) -> str:
    context = {key: _json_value(value) for key, value in stock.items()}
    return f"""You are a conservative NSE equity research assistant.

Use ONLY the database facts in STOCK_CONTEXT below. Do not use web knowledge,
do not infer missing figures, do not claim a future price, and do not give
personalized investment advice. Treat missing values as missing.

STOCK_CONTEXT:
{json.dumps(context, ensure_ascii=False, separators=(",", ":"))}

Return exactly one JSON object with this schema:
{{
  "signal": "BULLISH|NEUTRAL|BEARISH|INSUFFICIENT_DATA",
  "confidence": 0-100,
  "summary": "one factual sentence, maximum 240 characters",
  "strengths": ["up to 3 evidence-based points"],
  "risks": ["up to 3 evidence-based points"],
  "missing_data": ["important absent fields"],
  "data_used": ["field names from STOCK_CONTEXT only"]
}}
"""


def _extract_json(response: dict[str, Any]) -> dict[str, Any]:
    blocks = response.get("content", [])
    text = "".join(block.get("text", "") for block in blocks if isinstance(block, dict))
    start, end = text.find("{"), text.rfind("}") + 1
    if start < 0 or end <= start:
        raise BedrockAnalysisError("Claude did not return JSON")
    try:
        payload = json.loads(text[start:end])
    except json.JSONDecodeError as exc:
        raise BedrockAnalysisError("Claude returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise BedrockAnalysisError("Claude returned a non-object response")
    return payload


def _validate(payload: dict[str, Any], symbol: str, model: str) -> dict[str, Any]:
    signal = str(payload.get("signal", "INSUFFICIENT_DATA")).upper()
    if signal not in ALLOWED_SIGNALS:
        signal = "INSUFFICIENT_DATA"
    try:
        confidence = max(0, min(100, float(payload.get("confidence", 0))))
    except (TypeError, ValueError):
        confidence = 0.0

    def clean_list(name: str) -> list[str]:
        value = payload.get(name, [])
        if not isinstance(value, list):
            return []
        return [str(item)[:240] for item in value[:3]]

    return {
        "symbol": symbol.upper(),
        "signal": signal,
        "confidence": round(confidence, 1),
        "summary": str(payload.get("summary", ""))[:240],
        "strengths": clean_list("strengths"),
        "risks": clean_list("risks"),
        "missing_data": clean_list("missing_data"),
        "data_used": clean_list("data_used"),
        "model": model,
        "provider": "amazon-bedrock",
    }


def analyze_stock_context(stock: dict[str, Any]) -> dict[str, Any]:
    """Analyze one database-derived stock context with Bedrock Claude."""
    symbol = str(stock.get("symbol", "")).strip().upper()
    if not symbol:
        raise BedrockAnalysisError("Stock context must include a symbol")
    model = os.getenv("BEDROCK_CLAUDE_MODEL")
    if not model:
        raise BedrockAnalysisError("BEDROCK_CLAUDE_MODEL is not configured")
    try:
        response = _client().converse(
            modelId=model,
            messages=[{"role": "user", "content": [{"text": _prompt(stock)}]}],
            inferenceConfig={"maxTokens": 700, "temperature": 0.1},
        )
    except Exception as exc:  # AWS errors should be safe for the API caller
        logger.exception("Bedrock stock analysis failed for %s", symbol)
        raise BedrockAnalysisError("Bedrock stock analysis request failed") from exc
    return _validate(_extract_json(response.get("output", {}).get("message", {})), symbol, model)
