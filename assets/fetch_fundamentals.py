"""Fetch raw fundamentals per stock from yfinance (NSE). No scoring here.

Output: data/fundamentals/fundamentals_<date>.json, one entry per symbol with the
raw fields Yahoo returns, plus fetch status. Missing fields stay null.
"""
import json
import os
import datetime
import yfinance as yf

FIELDS = [
    "longName", "sector", "industry", "marketCap", "currentPrice", "regularMarketPrice",
    "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "trailingPE", "priceToBook", "trailingEps",
    "returnOnEquity", "returnOnAssets", "profitMargins", "operatingMargins",
    "revenueGrowth", "earningsGrowth", "totalRevenue", "freeCashflow", "operatingCashflow",
    "totalDebt", "totalCash", "debtToEquity", "heldPercentInsiders", "averageVolume",
]

# Core 15 (Top 15 tab) + Legacy 36 (Legacy tab), deduplicated, order kept
CORE_15 = ["RELIANCE", "WIPRO", "TMCV", "HEROMOTOCO", "AXISBANK", "NESTLEIND", "ICICIBANK",
           "ASIANPAINT", "BAJFINANCE", "BHARTIARTL", "TCS", "SBIN", "INFY", "MARUTI", "AUBANK"]
LEGACY_36 = ["ABB", "BAJAJ-AUTO", "BAJFINANCE", "BEL", "BHARTIARTL", "BRITANNIA", "BSE", "CDSL",
             "CHOLAFIN", "CUMMINSIND", "EICHERMOT", "GODFRYPHLP", "GRSE", "HAL", "HCLTECH",
             "HDFCAMC", "ICICIBANK", "IEX", "ITC", "KEI", "LT", "LUPIN", "M&M", "MAZDOCK",
             "MCX", "NAUKRI", "NETWEB", "PERSISTENT", "POLICYBZR", "RELIANCE", "SAFARI", "SBIN",
             "TITAGARH", "TITAN", "TMCV", "WAAREEENER"]


def universe():
    seen, out = set(), []
    for s in CORE_15 + LEGACY_36:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def fetch_one(symbol: str) -> dict:
    ticker = f"{symbol}.NS"
    try:
        info = yf.Ticker(ticker).info or {}
    except Exception as e:
        return {"symbol": symbol, "yahoo_ticker": ticker, "status": "error", "error": str(e)[:200]}
    values = {f: info.get(f) for f in FIELDS}
    populated = sum(v is not None for v in values.values())
    status = "ok" if populated > 0 else "empty"
    return {"symbol": symbol, "yahoo_ticker": ticker, "status": status,
            "populated_fields": populated, "total_fields": len(FIELDS), **values}


def main():
    rows = [fetch_one(s) for s in universe()]
    stamp = datetime.date.today().isoformat()
    path = os.path.join(os.path.dirname(__file__), "..", "data", "fundamentals", f"fundamentals_{stamp}.json")
    payload = {"fetched_at": datetime.datetime.now().isoformat(timespec="seconds"),
               "source": "yfinance", "count": len(rows), "stocks": rows}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    ok = sum(r["status"] == "ok" for r in rows)
    print(f"saved {path}: {ok}/{len(rows)} ok")
    for r in rows:
        if r["status"] != "ok":
            print("  not ok:", r["symbol"], r["status"], r.get("error", ""))


if __name__ == "__main__":
    main()
