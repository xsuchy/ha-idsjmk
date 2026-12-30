"""Async API client for the IDSJMK (IDS JMK) public transport API."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import API_URL, REQUEST_TIMEOUT_SECONDS


class IdsjmkApiError(Exception):
    """Raised when the IDSJMK API cannot be reached or returns an error."""


class IdsjmkApiClient:
    """Minimal client for https://www.idsjmk.cz/api/."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialize the client with a shared aiohttp session."""
        self._session = session

    async def async_get_line_state(self, line: int) -> dict[str, Any]:
        """Return the real-time traffic state for a line.

        Response shape (see https://www.idsjmk.cz/api/):
        {
            "lineId": 402,
            "lineName": "402",
            "cars": [
                {
                    "carNum": 21329,
                    "delayInMins": 0,
                    "finalStopId": 1429,
                    "finalStop": {"id": 293, "fullName": "...", ...},
                    "lastStop": {...},
                    ...
                },
                ...
            ],
            "averageDelay": 1,
            "medianDelay": 0,
            "color": "GREEN"
        }
        """
        url = API_URL.format(line=line)
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
                async with self._session.get(url) as response:
                    response.raise_for_status()
                    data = await response.json()
        except (TimeoutError, aiohttp.ClientError) as err:
            raise IdsjmkApiError(f"Error communicating with IDSJMK API: {err}") from err
        except ValueError as err:
            raise IdsjmkApiError("Invalid JSON returned by IDSJMK API") from err

        if not isinstance(data, dict) or "cars" not in data:
            raise IdsjmkApiError("Unexpected response from IDSJMK API")
        return data
