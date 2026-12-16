"""Policy gate for the daily refresh: each rule returns (ok, reason). A failed rule blocks the step it guards.

Rules are plain code and fixed thresholds. No model decides them.
Rejected values go to data_quarantine with the reason, so they can be reviewed later.
"""
import datetime as dt
import json

import psycopg

from dbconfig import TARGET

FRESH_SHARE = 0.95  # at least this share of active stocks must have a fresh sheet quote
CLOSE_SHARE = 0.95  # at least this share of active stocks must have a close for the session


def active_count(cur) -> int:
    cur.execute("SELECT COUNT(*) FROM securities WHERE COALESCE(is_active, true)")
    return cur.fetchone()[0]


def rule_sheet_prices_fresh(cur, now: dt.datetime) -> tuple[bool, str]:
    """Prices must be from the last 3 days, and cover most active stocks, before a close is built from them."""
    total = active_count(cur)
    cur.execute("""SELECT COUNT(DISTINCT security_id) FROM price_quotes
                   WHERE source = 'google_sheet' AND quoted_at > now() - interval '3 days'""")
    fresh = cur.fetchone()[0]
    if fresh >= FRESH_SHARE * total:
        return True, f"{fresh} / {total} stocks with a recent sheet price"
    return False, f"only {fresh} / {total} stocks with a recent sheet price (need {FRESH_SHARE:.0%})"


def rule_quotes_stored_for_day(cur, day: dt.date) -> tuple[bool, str]:
    """Quotes for the session must exist in the database, or the close would be empty."""
    cur.execute("""SELECT COUNT(DISTINCT security_id) FROM price_quotes
                   WHERE (quoted_at AT TIME ZONE 'Asia/Kolkata') BETWEEN (%s::date + TIME '09:15') AND (%s::date + TIME '15:30')""",
                (day, day))
    n = cur.fetchone()[0]
    total = active_count(cur)
    if n >= FRESH_SHARE * total:
        return True, f"{n} stocks with quotes in the {day} session"
    return False, f"only {n} / {total} stocks with quotes in the {day} session"


def rule_close_complete(cur, day: dt.date) -> tuple[bool, str]:
    """After the close is built, most active stocks must have a close for that day."""
    total = active_count(cur)
    cur.execute("""SELECT COUNT(*) FROM prices_daily p JOIN securities s ON s.id = p.security_id
                   WHERE p.trade_date = %s AND COALESCE(s.is_active, true)""", (day,))
    n = cur.fetchone()[0]
    if n >= CLOSE_SHARE * total:
        return True, f"{n} / {total} active stocks have a close for {day}"
    return False, f"only {n} / {total} active stocks have a close for {day}"


def rule_picks_have_scores(successes: int) -> tuple[bool, str]:
    """Picks are saved only when the scoring run produced at least one successful score."""
    if successes > 0:
        return True, f"{successes} successful scores"
    return False, "no successful scores, picks not saved"


def quarantine(cur, symbol: str, source: str, reason: str, payload: dict) -> None:
    """Record a rejected value so it can be reviewed. Nothing is deleted."""
    cur.execute("""INSERT INTO data_quarantine (symbol, security_id, source, reason, payload, quarantined_at)
                   VALUES (%s, (SELECT id FROM securities WHERE symbol = %s), %s, %s, %s, now())""",
                (symbol, symbol, source, reason, json.dumps(payload, default=str)))


def check_before_close(day: dt.date) -> tuple[bool, list[str]]:
    """Run the gate for the close step. Returns (allowed, messages)."""
    msgs = []
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        checks = [
            rule_quotes_stored_for_day(cur, day),
        ]
        for ok, msg in checks:
            msgs.append(("PASS " if ok else "BLOCK ") + msg)
        allowed = all(ok for ok, _ in checks)
    return allowed, msgs


def last_trading_day(today: dt.date) -> dt.date:
    """The most recent weekday on or before today. Weekends have no session, so their snapshot uses Friday's close."""
    day = today
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    return day


def check_before_close_snapshot(day: dt.date) -> tuple[bool, str]:
    """The Top 15 snapshot is saved only after the last trading session's close is complete."""
    session = last_trading_day(day)
    with psycopg.connect(TARGET) as conn, conn.cursor() as cur:
        ok, msg = rule_close_complete(cur, session)
    return ok, msg
