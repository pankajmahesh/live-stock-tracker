
@app.get("/api/graph-viz/connections/{symbol}")
def get_graph_connections(symbol: str):
    """Get graph connections for a stock (legacy endpoint - archived)."""
    return {"ok": False, "error": "Graph visualization module archived", "connections": []}



@app.get("/api/graph-viz/sector/{sector}")
def get_sector_graph(sector: str):
    """Get sector graph data (legacy endpoint - archived)."""
    return {"ok": False, "error": "Graph visualization module archived", "stocks": []}

