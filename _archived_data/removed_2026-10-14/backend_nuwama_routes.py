
@app.get("/api/nuwama/latest")
def get_nuwama_latest():
    """Get latest Nuwama portfolio data from DB cache (300s TTL)."""
    # First try DB cache (fast)
    nuwama_data = get_nuwama_holdings()
    if nuwama_data.get("ok") and nuwama_data.get("holdings"):
        return {
            "status": "ok",
            "holdings": nuwama_data.get("holdings", []),
            "count": nuwama_data.get("count", 0),
            "source": "db_cache",  # Indicates fast response from DB
            "asOf": datetime.datetime.now().isoformat()
        }

    # Fallback to empty if DB empty (CSV module archived)
    return {
        "status": "ok",
        "holdings": [],
        "source": "db_only",
        "asOf": datetime.datetime.now().isoformat()
    }



@app.post("/api/upload/nuwama-csv")
async def upload_nuwama_csv(file: str):
    """Upload Nuwama portfolio CSV to update legacy holdings (archived)."""
    return {"ok": False, "error": "CSV ingestion module archived; use tiered refresh system"}

