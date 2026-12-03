"""US stocks for the homepage: quotes for the watchlist, cached for 15 minutes.

Quotes come from the Tickertape US quotes endpoint, which is an internal endpoint, not a published API.
The cache keeps calls to about four an hour, however many people load the homepage.
Names come from the SEC company ticker list (data/us/sec_company_tickers.json). Indices and ETFs are not
in that list, so they show their symbol.
"""
import datetime
import json
import threading
import time
import urllib.request
from pathlib import Path

from fastapi import APIRouter

us_market_bp = APIRouter(prefix="/api", tags=["us-market"])

DATA = Path(__file__).resolve().parent.parent / "data" / "us"
QUOTES_URL = "https://gms-api.tickertape.in/quotes/US/latest?tickers={tickers}"
CACHE_SECONDS = 15 * 60


# Segment and area for each ticker (our classification; edit here). Area is where the company or fund is based,
# or the country a fund invests in. Tickers not listed fall into "Other" / "US".
SEGMENTS = [
    "Indices", "AI and tech leaders", "Semiconductors", "Space economy", "Commodities and metals",
    "Energy and clean energy", "Financials and crypto", "Healthcare", "Consumer and industrials",
    "Broad market ETFs", "Country and regional ETFs", "China and emerging internet", "Other",
]
SEGMENT_MAP = {
    "IXIC": ("Indices", "US"), "GSPC": ("Indices", "US"), "NDX": ("Indices", "US"), "DJI": ("Indices", "US"),
    "NVDA": ("AI and tech leaders", "US"), "MSFT": ("AI and tech leaders", "US"), "AAPL": ("AI and tech leaders", "US"),
    "GOOGL": ("AI and tech leaders", "US"), "GOOG": ("AI and tech leaders", "US"), "META": ("AI and tech leaders", "US"),
    "AMZN": ("AI and tech leaders", "US"), "ORCL": ("AI and tech leaders", "US"), "NOW": ("AI and tech leaders", "US"),
    "CRM": ("AI and tech leaders", "US"), "ADBE": ("AI and tech leaders", "US"), "PLTR": ("AI and tech leaders", "US"),
    "PANW": ("AI and tech leaders", "US"), "CRWD": ("AI and tech leaders", "US"), "NFLX": ("AI and tech leaders", "US"),
    "TSM": ("Semiconductors", "Taiwan"), "ASML": ("Semiconductors", "Netherlands"), "AMD": ("Semiconductors", "US"),
    "INTC": ("Semiconductors", "US"), "MU": ("Semiconductors", "US"), "QCOM": ("Semiconductors", "US"),
    "TXN": ("Semiconductors", "US"), "MRVL": ("Semiconductors", "US"), "AVGO": ("Semiconductors", "US"),
    "SKHY": ("Semiconductors", "Korea"), "SMH": ("Semiconductors", "US"), "SOXX": ("Semiconductors", "US"),
    "SPCX": ("Space economy", "US"), "RKLB": ("Space economy", "US"), "ASTS": ("Space economy", "US"),
    "LUNR": ("Space economy", "US"), "ACHR": ("Space economy", "US"), "RDW": ("Space economy", "US"),
    "ARKX": ("Space economy", "US"), "UFO": ("Space economy", "US"),
    "GLD": ("Commodities and metals", "US"), "SLV": ("Commodities and metals", "US"), "URA": ("Commodities and metals", "US"),
    "XME": ("Commodities and metals", "US"), "REMX": ("Commodities and metals", "US"), "CPER": ("Commodities and metals", "US"),
    "DJP": ("Commodities and metals", "US"), "GLTR": ("Commodities and metals", "US"),
    "XOM": ("Energy and clean energy", "US"), "CVX": ("Energy and clean energy", "US"), "SHEL": ("Energy and clean energy", "UK"),
    "VDE": ("Energy and clean energy", "US"), "XOP": ("Energy and clean energy", "US"), "EQT": ("Energy and clean energy", "US"),
    "FANG": ("Energy and clean energy", "US"), "ICLN": ("Energy and clean energy", "US"), "ENPH": ("Energy and clean energy", "US"),
    "GEV": ("Energy and clean energy", "US"), "VST": ("Energy and clean energy", "US"), "CEG": ("Energy and clean energy", "US"),
    "NEE": ("Energy and clean energy", "US"), "LIT": ("Energy and clean energy", "US"), "RIVN": ("Energy and clean energy", "US"),
    "JPM": ("Financials and crypto", "US"), "BAC": ("Financials and crypto", "US"), "WFC": ("Financials and crypto", "US"),
    "C": ("Financials and crypto", "US"), "GS": ("Financials and crypto", "US"), "BLK": ("Financials and crypto", "US"),
    "AXP": ("Financials and crypto", "US"), "MA": ("Financials and crypto", "US"), "V": ("Financials and crypto", "US"),
    "MCO": ("Financials and crypto", "US"), "VFH": ("Financials and crypto", "US"), "XLF": ("Financials and crypto", "US"),
    "COIN": ("Financials and crypto", "US"), "HOOD": ("Financials and crypto", "US"), "MSTR": ("Financials and crypto", "US"),
    "IBIT": ("Financials and crypto", "US"), "BLOK": ("Financials and crypto", "US"), "XYZ": ("Financials and crypto", "US"),
    "RIOT": ("Financials and crypto", "US"), "MARA": ("Financials and crypto", "US"), "BRK.B": ("Financials and crypto", "US"),
    "LLY": ("Healthcare", "US"), "JNJ": ("Healthcare", "US"), "PFE": ("Healthcare", "US"), "UNH": ("Healthcare", "US"),
    "ABT": ("Healthcare", "US"), "MRK": ("Healthcare", "US"), "ABBV": ("Healthcare", "US"), "VHT": ("Healthcare", "US"),
    "XLV": ("Healthcare", "US"),
    "KO": ("Consumer and industrials", "US"), "PEP": ("Consumer and industrials", "US"), "MCD": ("Consumer and industrials", "US"),
    "PG": ("Consumer and industrials", "US"), "MARS": ("Consumer and industrials", "US"), "F": ("Consumer and industrials", "US"),
    "T": ("Consumer and industrials", "US"),
    "VOO": ("Broad market ETFs", "US"), "VTV": ("Broad market ETFs", "US"), "VIG": ("Broad market ETFs", "US"),
    "SCHD": ("Broad market ETFs", "US"), "IWD": ("Broad market ETFs", "US"), "MOAT": ("Broad market ETFs", "US"),
    "EWJ": ("Country and regional ETFs", "Japan"), "EWT": ("Country and regional ETFs", "Taiwan"),
    "FLKR": ("Country and regional ETFs", "Korea"), "EWY": ("Country and regional ETFs", "Korea"),
    "EWZ": ("Country and regional ETFs", "Brazil"), "EWW": ("Country and regional ETFs", "Mexico"),
    "VWO": ("Country and regional ETFs", "Emerging markets"), "GXC": ("Country and regional ETFs", "China"),
    "FXI": ("Country and regional ETFs", "China"),
    "BABA": ("China and emerging internet", "China"), "BIDU": ("China and emerging internet", "China"),
    "LI": ("China and emerging internet", "China"), "JD": ("China and emerging internet", "China"),
    "PDD": ("China and emerging internet", "China"), "NTES": ("China and emerging internet", "China"),
    "MELI": ("China and emerging internet", "Latin America"),
}

_cache = {"at": 0.0, "body": None}
_lock = threading.Lock()


def _tickers() -> list[str]:
    return (DATA / "tickers.txt").read_text().strip().split(",")


def _names() -> dict[str, str]:
    path = DATA / "sec_company_tickers.json"
    if not path.exists():
        return {}
    return {v["ticker"].upper(): v["title"] for v in json.loads(path.read_text()).values()}


def _quotes(tickers: list[str]) -> dict:
    with urllib.request.urlopen(QUOTES_URL.format(tickers=",".join(tickers)), timeout=30) as r:
        return json.loads(r.read()).get("data") or {}


def _build() -> dict:
    tickers = _tickers()
    names = _names()
    quotes = _quotes(tickers)
    rows = []
    for t in tickers:
        q = quotes.get(t)
        if not q:
            continue
        price, prev = q.get("p"), q.get("lcp")
        change = round((price - prev) / prev * 100, 2) if price and prev else None
        seg, area = SEGMENT_MAP.get(t, ("Other", "US"))
        rows.append({
            "segment": seg,
            "area": area,
            "symbol": t,
            "name": names.get(t.replace(".", "-"), names.get(t)) or t,
            "price": price,
            "prevClose": prev,
            "changePct": change,
            "volume": q.get("v"),
        })
    order = {name: i for i, name in enumerate(SEGMENTS)}
    rows.sort(key=lambda r: order.get(r["segment"], len(order)))
    return {"status": "ok", "segments": SEGMENTS, "rows": rows, "asOf": datetime.datetime.now().isoformat()}


@us_market_bp.get("/us-market")
def us_market():
    with _lock:
        if _cache["body"] is None or time.time() - _cache["at"] > CACHE_SECONDS:
            try:
                _cache["body"] = _build()
                _cache["at"] = time.time()
            except Exception as e:  # keep the last good data if the source is down
                if _cache["body"] is None:
                    return {"status": "error", "error": str(e), "rows": []}
        return _cache["body"]
