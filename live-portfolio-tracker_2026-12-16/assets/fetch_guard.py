"""Switch for external data fetches triggered through the API.

Off by default. Turn on with ALLOW_EXTERNAL_FETCH=1 once the stored data is verified.
Refresh endpoints call assert_external_fetch_allowed() first and get HTTP 423 while it is off.
"""
import os

from fastapi import HTTPException


def external_fetch_enabled() -> bool:
    return os.environ.get("ALLOW_EXTERNAL_FETCH", "0") == "1"


def assert_external_fetch_allowed(endpoint: str) -> None:
    if not external_fetch_enabled():
        raise HTTPException(
            status_code=423,
            detail=(f"{endpoint} is disabled: external data fetching is off until the stored data "
                    "is verified. Set ALLOW_EXTERNAL_FETCH=1 to enable."),
        )
