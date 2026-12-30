"""Data update coordinator for the IDSJMK integration."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import IdsjmkApiClient, IdsjmkApiError
from .const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN

_LOGGER = logging.getLogger(__name__)


class IdsjmkDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator polling the traffic state of a single line."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: IdsjmkApiClient,
        line: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} line {line}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL_SECONDS),
        )
        self.client = client
        self.line = line

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch the latest traffic state for the line."""
        try:
            return await self.client.async_get_line_state(self.line)
        except IdsjmkApiError as err:
            raise UpdateFailed(str(err)) from err
