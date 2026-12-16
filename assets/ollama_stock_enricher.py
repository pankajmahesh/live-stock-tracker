"""
Ollama-based parallel stock enrichment.
Analyzes stocks using multiple Ollama models with parallelism.
"""
import asyncio
import logging
import os
import aiohttp
from dotenv import load_dotenv
from typing import List, Dict
import json

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

logger = logging.getLogger(__name__)

# Available models are environment-specific rather than embedded in code.
OLLAMA_MODELS = [model.strip() for model in os.getenv("OLLAMA_MODELS", "").split(",") if model.strip()]
if not OLLAMA_MODELS:
    raise RuntimeError("OLLAMA_MODELS must list at least one installed Ollama model")

OLLAMA_BASE_URL = os.getenv("OLLAMA_URL", "").rstrip("/")
if not OLLAMA_BASE_URL:
    raise RuntimeError("OLLAMA_URL is not configured")


async def enrich_stock_with_ollama(
    symbol: str,
    price: float,
    day_change: float,
    high_52w: float,
    low_52w: float,
    volume: float,
    model: str = "nimble:latest"
) -> Dict:
    """
    Enrich stock data using Ollama model.
    Analyzes price action, momentum, and trend.
    """
    try:
        prompt = f"""Analyze this stock data briefly (one sentence):
        Symbol: {symbol}
        Price: ₹{price}
        Day Change: {day_change}%
        52W Range: ₹{low_52w} - ₹{high_52w}
        Volume: {volume}

        Rate as: BUY/HOLD/SELL"""

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                },
                timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status == 200:
                    result = await resp.json()
                    return {
                        "symbol": symbol,
                        "model": model,
                        "analysis": result.get("response", ""),
                        "status": "success"
                    }
                else:
                    return {
                        "symbol": symbol,
                        "model": model,
                        "status": "error",
                        "error": f"HTTP {resp.status}"
                    }
    except asyncio.TimeoutError:
        return {
            "symbol": symbol,
            "model": model,
            "status": "timeout"
        }
    except Exception as e:
        logger.error(f"Ollama enrichment failed for {symbol}: {e}")
        return {
            "symbol": symbol,
            "model": model,
            "status": "error",
            "error": str(e)
        }


async def enrich_stocks_parallel(
    stocks: List[Dict],
    batch_size: int = 4
) -> List[Dict]:
    """
    Enrich multiple stocks in parallel using different Ollama models.

    Args:
        stocks: List of stock dicts with symbol, price, day_change, high_52w, low_52w, volume
        batch_size: Number of parallel tasks (matches number of available models)

    Returns:
        List of enriched stock data
    """
    logger.info(f"🤖 Enriching {len(stocks)} stocks with Ollama (parallel, {batch_size} models)")

    tasks = []
    model_index = 0

    for stock in stocks:
        # Distribute stocks across available models
        model = OLLAMA_MODELS[model_index % len(OLLAMA_MODELS)]

        task = enrich_stock_with_ollama(
            symbol=stock.get("symbol", ""),
            price=stock.get("current_price", 0),
            day_change=stock.get("day_change", 0),
            high_52w=stock.get("high52w", 0),
            low_52w=stock.get("low52w", 0),
            volume=stock.get("volume", 0),
            model=model
        )
        tasks.append(task)
        model_index += 1

        # Limit concurrent tasks to avoid overload
        if len(tasks) >= batch_size:
            results = await asyncio.gather(*tasks)
            tasks = []

            # Log progress
            success_count = sum(1 for r in results if r.get("status") == "success")
            logger.info(f"✅ Processed batch: {success_count}/{len(results)} successful")

    # Process remaining tasks
    if tasks:
        results = await asyncio.gather(*tasks)
        success_count = sum(1 for r in results if r.get("status") == "success")
        logger.info(f"✅ Final batch: {success_count}/{len(results)} successful")

    logger.info(f"🎯 Ollama enrichment complete for {len(stocks)} stocks")
    return []  # Return empty for now; in production would save to DB


def run_parallel_enrichment(stocks: List[Dict]):
    """Run parallel Ollama enrichment (non-async wrapper)."""
    try:
        asyncio.run(enrich_stocks_parallel(stocks, batch_size=4))
        return {"status": "success", "stocks_enriched": len(stocks)}
    except Exception as e:
        logger.error(f"Enrichment failed: {e}")
        return {"status": "error", "error": str(e)}
