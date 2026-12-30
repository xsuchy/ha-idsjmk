"""Config flow for the IDSJMK integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import IdsjmkApiClient, IdsjmkApiError
from .const import CONF_LINE, CONF_STOP, CONF_STOP_ID, CONF_STOP_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

LINE_SCHEMA = vol.Schema({vol.Required(CONF_LINE): str})


def _stops_from_line_state(state: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Collect distinct stops (id -> {name, zone}) from a line's traffic state.

    Every car embeds its last stop and final stop, so the stops that can
    actually be watched for a line are exactly the ones collected here.
    """
    stops: dict[int, dict[str, Any]] = {}
    for car in state.get("cars", []):
        for key in ("finalStop", "lastStop"):
            stop = car.get(key) or {}
            stop_id = stop.get("id")
            name = stop.get("fullName") or stop.get("chapsName")
            if stop_id is not None and name:
                stops.setdefault(stop_id, {"name": name, "zone": stop.get("zone")})
    return stops


def _stop_label(stop: dict[str, Any]) -> str:
    """Human-readable label for the stop dropdown."""
    label = stop["name"]
    if stop.get("zone") is not None:
        label += f" (zone {stop['zone']})"
    return label


class IdsjmkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for IDSJMK."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._line: int | None = None
        self._stops: dict[int, dict[str, Any]] = {}

    async def _async_fetch_line_state(self, line: int) -> dict[str, Any]:
        """Fetch the traffic state of a line through the shared session."""
        client = IdsjmkApiClient(async_get_clientsession(self.hass))
        return await client.async_get_line_state(line)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: ask for and validate the line number."""
        errors: dict[str, str] = {}

        if user_input is not None:
            line_raw = str(user_input[CONF_LINE]).strip()
            if not line_raw.isdigit():
                errors[CONF_LINE] = "invalid_line"
            else:
                line = int(line_raw)
                try:
                    state = await self._async_fetch_line_state(line)
                except IdsjmkApiError:
                    errors["base"] = "cannot_connect"
                else:
                    if state.get("lineId") != line:
                        errors[CONF_LINE] = "invalid_line"
                    else:
                        self._line = line
                        self._stops = _stops_from_line_state(state)
                        return await self.async_step_stop()

        return self.async_show_form(
            step_id="user", data_schema=LINE_SCHEMA, errors=errors
        )

    async def async_step_stop(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: pick the bus stop from a dropdown of stop names.

        The dropdown is built from the stops the line's vehicles currently
        report; a stop ID can also be typed in directly (custom value).
        """
        errors: dict[str, str] = {}
        options = [
            SelectOptionDict(value=str(stop_id), label=_stop_label(stop))
            for stop_id, stop in sorted(
                self._stops.items(), key=lambda item: item[1]["name"].lower()
            )
        ]

        if user_input is not None:
            raw = str(user_input[CONF_STOP]).strip()
            stop_id: int | None = None
            if raw.isdigit():
                stop_id = int(raw)
            else:
                matches = [
                    sid
                    for sid, stop in self._stops.items()
                    if stop["name"].lower() == raw.lower()
                ]
                if matches:
                    stop_id = matches[0]

            if stop_id is None:
                errors[CONF_STOP] = "invalid_stop"
            else:
                await self.async_set_unique_id(f"{self._line}_{stop_id}")
                self._abort_if_unique_id_configured()
                stop_name = self._stops.get(stop_id, {}).get("name", str(stop_id))
                return self.async_create_entry(
                    title=f"Bus {self._line} – {stop_name}",
                    data={
                        CONF_LINE: self._line,
                        CONF_STOP_ID: stop_id,
                        CONF_STOP_NAME: stop_name,
                    },
                )

        stop_schema = vol.Schema(
            {
                vol.Required(CONF_STOP): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="stop", data_schema=stop_schema, errors=errors
        )
