"""
Ollama Conviction Engine v2 - QUALITY-FIRST SYSTEM
Focuses on: High conviction (80-90%), accurate trends, clear verdicts, NO hallucination
"""
import asyncio
import logging
import os
import re
import aiohttp
from dotenv import load_dotenv
from typing import Callable, List, Dict, Optional
import json

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

logger = logging.getLogger(__name__)

# Models are selected per environment; local development can use installed
# Ollama models while EC2 keeps Ollama disabled.
OLLAMA_MODELS = [model.strip() for model in os.getenv("OLLAMA_MODELS", "").split(",") if model.strip()]
if not OLLAMA_MODELS:
    raise RuntimeError("OLLAMA_MODELS must list at least one installed Ollama model")

OLLAMA_BASE_URL = os.getenv("OLLAMA_URL", "").rstrip("/")
if not OLLAMA_BASE_URL:
    raise RuntimeError("OLLAMA_URL is not configured")
# A cold 7B model load can exceed 30s, which silently turned into "timeout" results.
OLLAMA_TIMEOUT_SEC = int(os.getenv("OLLAMA_TIMEOUT_SEC", "120"))
# Only needed for Ollama cloud (https://ollama.com). Local calls send no key.
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "")
# Optional context window cap. A large window makes the KV cache, and so the model's memory, much bigger.
# 0 means no option is sent (Ollama default). The weekly job sets this.
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "0"))

# Quality thresholds (must match conviction_tracker.py)
MIN_MARKET_CAP_CR = 500
MIN_VOLUME = 500000
MAX_PLEDGE_RATIO = 0.10
MIN_ROE = 0.05
MAX_DE_RATIO = 2.5


def technicals_block(technicals: Optional[dict], price: float) -> str:
    """Prompt section with the stored daily indicators. Empty when no indicators are given."""
    if not technicals:
        return ""
    lines = [f"TECHNICAL INDICATORS (daily closes, as of {technicals.get('trade_date', 'latest')}):"]
    rsi = technicals.get("rsi")
    if rsi is not None:
        zone = "oversold (below 30)" if rsi < 30 else "overbought (above 70)" if rsi > 70 else "neutral (30-70)"
        lines.append(f"- RSI(14): {rsi:.1f}, {zone}")
    macd, signal = technicals.get("macd_line"), technicals.get("macd_signal")
    if macd is not None and signal is not None:
        lines.append(f"- MACD: {macd:.2f} vs signal {signal:.2f} ({'above' if macd > signal else 'below'} signal)")
    for key, label in (("sma20", "SMA20"), ("sma50", "SMA50")):
        avg = technicals.get(key)
        if avg is not None and price:
            lines.append(f"- Price vs {label} (₹{avg:.0f}): {'above' if price > avg else 'below'}")
    upper, lower = technicals.get("bb_upper"), technicals.get("bb_lower")
    if upper is not None and lower is not None and upper > lower and price:
        lines.append(f"- Bollinger position: {(price - lower) / (upper - lower) * 100:.0f}% of the band (0 = lower, 100 = upper)")
    return "\n".join(lines) + "\n\n" if len(lines) > 1 else ""


async def analyze_stock_conviction(
    symbol: str,
    price: float,
    day_change: float,
    high_52w: float,
    low_52w: float,
    volume: float,
    market_cap: float = None,
    model: str = "mistral:7b",
    fundamentals: dict = None,
    technicals: dict = None
) -> Dict:
    """
    Analyze stock with Ollama to generate conviction score (80-90% target for quality stocks).

    Returns:
    {
        "symbol": str,
        "conviction": float (0-100, target 80-90 for quality),
        "trend": str (uptrend/downtrend/sideways),
        "verdict": str (BUY/HOLD/SELL),
        "quality_score": float (0-100),
        "reasoning": str (short explanation, no hallucination),
        "model": str,
        "status": str
    }
    """
    try:
        # Missing market data is treated as unknown (0), so the comparisons below cannot fail on None
        price = price or 0
        high_52w = high_52w or 0
        low_52w = low_52w or 0
        day_change = day_change or 0
        volume = volume or 0
        market_cap = market_cap or 0

        # Calculate technical metrics
        price_position = (price - low_52w) / (high_52w - low_52w) if (high_52w > low_52w) else 0.5

        # Determine trend from price position
        if price_position > 0.7:
            price_trend = "Near 52-week high - Strong uptrend"
        elif price_position > 0.5:
            price_trend = "Above midpoint - Uptrend"
        elif price_position > 0.3:
            price_trend = "Below midpoint - Downtrend"
        else:
            price_trend = "Near 52-week low - Oversold"

        # Quality assessment (0-100)
        quality_score = 0
        quality_factors = []

        if volume and volume >= MIN_VOLUME:
            quality_score += 20
            quality_factors.append("Good volume")
        if market_cap and market_cap >= MIN_MARKET_CAP_CR:
            quality_score += 30
            quality_factors.append("Large cap (₹500Cr+)")
        if day_change >= 0:
            quality_score += 15
            quality_factors.append("Positive momentum")
        if price_position > 0.4:
            quality_score += 20
            quality_factors.append("Healthy price zone")
        if price_position < 0.3:
            quality_score += 15
            quality_factors.append("Bounce opportunity")

        quality_text = ", ".join(quality_factors) if quality_factors else "Limited positive signals"

        # Fundamentals from the stored Screener data (only the fields that are present)
        f = fundamentals or {}
        def _fmt(v, suffix="", digits=1):
            return "not available" if v is None else f"{float(v):.{digits}f}{suffix}"
        fundamentals_block = f"""FUNDAMENTALS (Screener.in, stored):
- Quality score (rule-based, 0-100): {_fmt(f.get('quality_score'), '', 0)}
- ROE: {_fmt(f.get('roe_pct'), '%')} | ROCE: {_fmt(f.get('roce_pct'), '%')} | ROIC: {_fmt(f.get('roic_pct'), '%')}
- Profit CAGR 3y: {_fmt(f.get('profit_cagr_3y'), '%')} | Sales CAGR 3y: {_fmt(f.get('sales_cagr_3y'), '%')}
- Debt to equity: {_fmt(f.get('debt_to_equity'), '', 2)} | Promoter holding: {_fmt(f.get('promoter_pct'), '%')}
- P/E: {_fmt(f.get('stock_pe'))} vs industry P/E: {_fmt(f.get('industry_pe'))} | Price to book: {_fmt(f.get('price_to_book'))}
"""

        # Build analytical prompt - NO HALLUCINATION
        prompt = f"""Analyze this NSE stock ONLY based on provided data. Be factual, not creative.

STOCK DATA (Real):
- Symbol: {symbol}
- Current Price: ₹{price:.2f}
- Day Change: {day_change:+.2f}%
- 52W Range: ₹{low_52w:.0f} - ₹{high_52w:.0f}
- Volume: {volume:,.0f} shares
- Price Position: {(price_position*100):.0f}% of 52W range

TECHNICAL ANALYSIS:
- Trend Signal: {price_trend}
- Volume Status: {"Strong" if volume >= MIN_VOLUME else "Weak"}
- Momentum: {"Positive" if day_change > 0 else "Negative"}

{technicals_block(technicals, price)}QUALITY FACTORS (0-100):
{quality_text}
Quality Score: {min(100, quality_score)}/100

{fundamentals_block}
ANALYZE:
1. Conviction Level (0-100): weigh the fundamentals (returns, growth, leverage, valuation vs industry) together with the price and momentum data.
   Give a specific number that follows from the evidence. Do not default to 50: 50 only if the evidence is genuinely mixed.

2. Trend: uptrend/downtrend/sideways (1 word only)

3. Verdict: BUY/HOLD/SELL (based on quality + momentum, 1 word only)

4. Reasoning: ONE sentence explaining conviction (no made-up data)

RESPOND IN JSON:
{{"conviction": <0-100>, "trend": "<trend>", "verdict": "<verdict>", "reasoning": "<one sentence>"}}"""

        # Call Ollama
        headers = {"Authorization": f"Bearer {OLLAMA_API_KEY}"} if OLLAMA_API_KEY else None
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",  # Ollama returns valid JSON only (fewer parse failures)
                    "temperature": 0.3,  # Low temperature = factual, not creative
                    **({"options": {"num_ctx": OLLAMA_NUM_CTX}} if OLLAMA_NUM_CTX > 0 else {}),
                },
                timeout=aiohttp.ClientTimeout(total=OLLAMA_TIMEOUT_SEC)
            ) as resp:
                if resp.status != 200:
                    return {
                        "symbol": symbol,
                        "quality_score": min(100, quality_score),
                        "reasoning": None,
                        "model": model,
                        "status": f"error_{resp.status}"
                    }

                result = await resp.json()
                response_text = result.get("response", "")

                # Parse JSON response with fallback strategies
                parsed = None
                try:
                    # Strategy 1: Extract JSON from response
                    json_start = response_text.find("{")
                    json_end = response_text.rfind("}") + 1
                    if json_start >= 0 and json_end > json_start:
                        json_str = response_text[json_start:json_end]
                        parsed = json.loads(json_str)
                except (json.JSONDecodeError, ValueError):
                    pass

                # Strategy 2: If JSON parsing failed, try to extract values from text
                if not parsed:
                    try:
                        parsed = {}
                        # Extract conviction: look for "conviction": <number> or conviction <number>
                        conv_match = re.search(r'"?conviction"?\s*:\s*(\d+)', response_text, re.IGNORECASE)
                        if conv_match:
                            parsed["conviction"] = int(conv_match.group(1))

                        # Extract trend
                        if "uptrend" in response_text.lower():
                            parsed["trend"] = "uptrend"
                        elif "downtrend" in response_text.lower():
                            parsed["trend"] = "downtrend"
                        else:
                            parsed["trend"] = "sideways"

                        # Extract verdict
                        if "BUY" in response_text.upper():
                            parsed["verdict"] = "BUY"
                        elif "SELL" in response_text.upper():
                            parsed["verdict"] = "SELL"
                        else:
                            parsed["verdict"] = "HOLD"

                        parsed["reasoning"] = response_text[:100]
                    except:
                        pass

                # A reply without a conviction number is a failed run, never a default score
                if parsed and "conviction" not in parsed:
                    logger.warning(f"No conviction value in model reply for {symbol}")
                    return {
                        "symbol": symbol,
                        "quality_score": min(100, quality_score),
                        "reasoning": None,
                        "model": model,
                        "status": "parse_failed"
                    }

                # If we got some parsing result, use it
                if parsed:
                    try:
                        conviction = float(parsed["conviction"])
                        trend = str(parsed.get("trend", "sideways")).lower()
                        verdict = str(parsed.get("verdict", "HOLD")).upper()
                        reasoning = str(parsed.get("reasoning", "Analysis complete"))[:100]

                        # Validate and clamp values
                        conviction = max(0, min(100, conviction))
                        trend = "uptrend" if "up" in trend else "downtrend" if "down" in trend else "sideways"
                        verdict = "BUY" if "BUY" in verdict else "SELL" if "SELL" in verdict else "HOLD"

                        # No cap: the model's conviction is saved as it is. The quality score is stored alongside it.

                        return {
                            "symbol": symbol,
                            "conviction": conviction,
                            "trend": trend,
                            "verdict": verdict,
                            "quality_score": min(100, quality_score),
                            "reasoning": reasoning,
                            "model": model,
                            "status": "success"
                        }
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Conversion error for {symbol}: {e}")
                else:
                    logger.warning(f"Parse error for {symbol}: Could not extract JSON or values")

                # Fallback: return defaults
                return {
                    "symbol": symbol,
                    "quality_score": min(100, quality_score),
                    "reasoning": None,
                    "model": model,
                    "status": "parse_error"
                }

    except asyncio.TimeoutError:
        return {
            "symbol": symbol,
            "quality_score": None,
            "reasoning": None,
            "model": model,
            "status": "timeout"
        }
    except Exception as e:
        logger.error(f"Conviction analysis failed for {symbol}: {e}")
        return {
            "symbol": symbol,
            "quality_score": None,
            "reasoning": None,
            "model": model,
            "status": "error"
        }


def combine_models(symbol: str, outs: list) -> Dict:
    """Combine the model results for one stock.

    Both models succeeded: conviction is their mean; the score is 'confident' when they agree within 10 points
    and give the same trend and verdict. A single successful model is kept but marked not confident.
    """
    ok = [o for o in outs if o.get("status") == "success"]
    base = {"symbol": symbol, "model_a": outs[0].get("model") if outs else None,
            "model_b": outs[1].get("model") if len(outs) > 1 else None,
            "conviction_a": outs[0].get("conviction") if outs else None,
            "conviction_b": outs[1].get("conviction") if len(outs) > 1 else None}
    if not ok:
        return {**base, "status": "error", "reason": outs[0].get("status") if outs else "no result",
                "agreement_gap": None, "confident": False}
    if len(ok) == 1:
        o = ok[0]
        return {**base, "status": "success", "conviction": o["conviction"], "trend": o["trend"],
                "verdict": o["verdict"], "quality_score": o.get("quality_score"), "reasoning": o.get("reasoning"),
                "agreement_gap": None, "confident": False}
    a, b = outs[0], outs[1]
    gap = abs(float(a["conviction"]) - float(b["conviction"]))
    agree = gap <= 10 and a["trend"] == b["trend"] and a["verdict"] == b["verdict"]
    reasoning = a["reasoning"] if agree else f"Models disagree: {a['verdict']} at {a['conviction']:.0f} vs {b['verdict']} at {b['conviction']:.0f}"
    return {**base, "status": "success", "conviction": round((float(a["conviction"]) + float(b["conviction"])) / 2, 2),
            "trend": a["trend"] if a["trend"] == b["trend"] else "sideways",
            "verdict": a["verdict"] if a["verdict"] == b["verdict"] else "HOLD",
            "quality_score": a.get("quality_score"), "reasoning": reasoning,
            "agreement_gap": round(gap, 2), "confident": agree}


async def enrich_stocks_batch(
    stocks: List[Dict],
    batch_size: int = 4,
    on_result: Optional[Callable[[Dict], None]] = None,
) -> List[Dict]:
    """
    Enrich multiple stocks in TRUE parallel using semaphore to limit concurrency.

    OPTIMIZATION: Create all tasks upfront, process all concurrently with semaphore.
    This avoids sequential batch processing and maximizes parallelism.

    Args:
        stocks: List of stock dicts with symbol, price, day_change, high_52w, low_52w, volume
        batch_size: Max concurrent tasks (4 = 4 models running simultaneously)

    Returns:
        List of enriched stock analysis
    """
    if not stocks:
        return []

    logger.info(f"🚀 CONVICTION ENGINE v3 (OPTIMIZED): Analyzing {len(stocks)} stocks, max {batch_size} concurrent")

    # Create semaphore to limit concurrent Ollama requests
    semaphore = asyncio.Semaphore(batch_size)

    async def analyze_with_semaphore(stock, model_idx):
        """Wrap analyze_stock_conviction with semaphore for concurrency limiting."""
        async with semaphore:
            result = await analyze_stock_conviction(
                symbol=stock.get("symbol", ""),
                price=stock.get("current_price", 0),
                day_change=stock.get("day_change", 0),
                high_52w=stock.get("high52w", 0),
                low_52w=stock.get("low52w", 0),
                volume=stock.get("volume", 0),
                market_cap=stock.get("market_cap_cr", 0),
                model=OLLAMA_MODELS[model_idx % len(OLLAMA_MODELS)],
                fundamentals=stock.get("fundamentals"),
                technicals=stock.get("technicals")
            )
            return result

    # Create all tasks upfront (true parallelism, not sequential batches)
    start_time = asyncio.get_event_loop().time()
    n = len(OLLAMA_MODELS)

    async def score_stock(stock):
        # Both models for this stock, combined, then reported right away (progress per stock)
        outs = await asyncio.gather(*[analyze_with_semaphore(stock, m) for m in range(n)])
        combined = combine_models(stock.get("symbol", ""), list(outs))
        if on_result:
            try:
                on_result(combined)
            except Exception as cb_err:
                logger.error(f"on_result callback failed for {combined.get('symbol')}: {cb_err}")
        return combined

    results = await asyncio.gather(*[score_stock(stock) for stock in stocks])

    elapsed_sec = asyncio.get_event_loop().time() - start_time
    elapsed_min = elapsed_sec / 60

    # Summary
    successful = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "success")
    avg_conviction = sum(r.get("conviction", 50) for r in results if isinstance(r, dict)) / len(results) if results else 0
    high_conviction = sum(1 for r in results if isinstance(r, dict) and r.get("conviction", 0) >= 75)

    throughput = len(stocks) / elapsed_sec if elapsed_sec > 0 else 0

    logger.info(f"✅ CONVICTION ENGINE COMPLETE")
    logger.info(f"  Processed: {len(results)} stocks in {elapsed_min:.1f}m ({throughput:.1f} stocks/sec)")
    logger.info(f"  Success Rate: {successful}/{len(results)} ({100*successful//len(results) if results else 0}%)")
    logger.info(f"  Average Conviction: {avg_conviction:.1f}%")
    logger.info(f"  High Conviction (≥75%): {high_conviction}/{len(results)}")

    return results


def run_enrichment(stocks: List[Dict]) -> List[Dict]:
    """Non-async wrapper for enrichment."""
    return asyncio.run(enrich_stocks_batch(stocks, batch_size=len(OLLAMA_MODELS)))
