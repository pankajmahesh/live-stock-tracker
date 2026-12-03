def run_sheet_refresh(csv_text=None):
    csv_text = csv_text or fetch_live_sheet()
    now = datetime.datetime.now().isoformat(timespec="seconds")
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    if not rows:
        return {"ok": False, "error": "sheet is empty"}

    conn = sqlite3.connect(DB_FILE, timeout=10)
    updated = inserted = skipped = 0
    try:
        with conn:  # one transaction for the whole refresh
            for row in rows:
                symbol = (_column(row, "Symbol") or "").strip().upper()
                if not symbol or symbol in EXCLUDED_SYMBOLS:
                    skipped += 1
                    continue

                price = _positive(_column(row, "Price", "CMP"))
                volume = _positive(_column(row, "Volume"))
                mcap_inr = _positive(_column(row, "marketcap", "Market Cap"))
                high52 = _positive(_column(row, "high52", "52 Week High"))
                low52 = _positive(_column(row, "low52", "52 Week Low"))
                market_cap_cr = None if mcap_inr is None else mcap_inr / 1e7

                if price is None:
                    skipped += 1   # no price, nothing reliable to write
                    continue

                exists = conn.execute("SELECT 1 FROM stocks_master WHERE symbol = ?", (symbol,)).fetchone()
                if exists:
                    # COALESCE: a missing sheet value keeps the stored value
                    conn.execute(
                        """UPDATE stocks_master SET
                               current_price = ?,
                               volume        = COALESCE(?, volume),
                               market_cap_cr = COALESCE(?, market_cap_cr),
                               high52w       = COALESCE(?, high52w),
                               low52w        = COALESCE(?, low52w),
                               source        = 'google_sheets',
                               validation_status = 'accepted',
                               validated_at  = ?,
                               updated_at    = ?
                           WHERE symbol = ?""",
                        (price, volume, market_cap_cr, high52, low52, now, now, symbol),
                    )
                    updated += 1
                else:
                    conn.execute(
                        """INSERT INTO stocks_master (symbol, company_name, current_price, volume, market_cap_cr,
                               high52w, low52w, source, validation_status, validated_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, 'google_sheets', 'accepted', ?, ?)""",
                        (symbol, symbol, price, volume, market_cap_cr, high52, low52, now, now),
                    )
                    inserted += 1
    finally:
        conn.close()

    logger.info(f"sheet refresh: updated={updated} inserted={inserted} skipped={skipped}")
    return {"ok": True, "source": "google_sheets", "rows": len(rows), "updated": updated,
            "inserted": inserted, "skipped": skipped, "timestamp": now}


SYNC_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS sheet_sync_runs (
    id           INTEGER PRIMARY KEY,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    status       TEXT NOT NULL CHECK (status IN ('running', 'ok', 'failed')),
    rows         INTEGER,
    updated      INTEGER,
    inserted     INTEGER,
    skipped      INTEGER,
    range_loaded INTEGER,
    error        TEXT
);
"""


def _log_start(conn, started):
    cur = conn.execute("INSERT INTO sheet_sync_runs (started_at, status) VALUES (?, 'running')", (started,))
    conn.commit()
    return cur.lastrowid


def _log_finish(conn, run_id, status, result=None, error=None):
    result = result or {}
    conn.execute(
        """UPDATE sheet_sync_runs SET finished_at = ?, status = ?, rows = ?, updated = ?, inserted = ?,
               skipped = ?, range_loaded = ?, error = ? WHERE id = ?""",
        (datetime.datetime.now().isoformat(timespec="seconds"), status, result.get("rows"),
         result.get("updated"), result.get("inserted"), result.get("skipped"),
         result.get("range_loaded"), error, run_id),
    )
    conn.commit()


def scheduled_sheet_import():
    """Every 30 minutes: one fetch of the live sheet, then prices and 52-week ranges.

    Runs inside the scheduler, not the API, so it is not gated by ALLOW_EXTERNAL_FETCH.
    Never raises: a failed run is logged and the next run tries again.
    """
    from nse_52w_fetcher import _load_sync as load_52w

    started = datetime.datetime.now().isoformat(timespec="seconds")
    conn = sqlite3.connect(DB_FILE, timeout=10)
    conn.executescript(SYNC_LOG_SCHEMA)
    run_id = _log_start(conn, started)
    try:
        csv_text = fetch_live_sheet()
        result = run_sheet_refresh(csv_text)
        range_result = load_52w(csv_text)
        if not range_result.get("ok"):
            raise RuntimeError(range_result.get("error", "52-week load failed"))
        result["range_loaded"] = range_result.get("loaded")
        _log_finish(conn, run_id, "ok", result)
        logger.info(f"sheet import ok: {result}")
        return result
    except Exception as e:
        _log_finish(conn, run_id, "failed", error=str(e)[:500])
        logger.error(f"sheet import failed: {e}")
        return {"ok": False, "error": str(e)}
    finally:
        conn.close()
