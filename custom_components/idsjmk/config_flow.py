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
from .const import CONF_DIRECTION, CONF_LINE, CONF_STOP_ID, CONF_STOP_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

LINE_SCHEMA = vol.Schema({vol.Required(CONF_LINE): str})


def _directions_from_line_state(state: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Collect the line's directions (id -> {name, zone}) from a traffic state.

    A direction is identified by the destination (final stop) of a vehicle's
    trip — the same field the sensor matches on.
    """
    directions: dict[int, dict[str, Any]] = {}
    for car in state.get("cars", []):
        stop = car.get("finalStop") or {}
        stop_id = stop.get("id")
        name = stop.get("fullName") or stop.get("chapsName")
        if stop_id is not None and name:
            directions.setdefault(stop_id, {"name": name, "zone": stop.get("zone")})
    return directions


def _direction_label(stop: dict[str, Any]) -> str:
    """Human-readable label for the direction dropdown."""
    label = f"→ {stop['name']}"
    if stop.get("zone") is not None:
        label += f" (zone {stop['zone']})"
    return label


class IdsjmkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for IDSJMK."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._line: int | None = None
        self._directions: dict[int, dict[str, Any]] = {}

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
                        self._directions = _directions_from_line_state(state)
                        return await self.async_step_direction()

        return self.async_show_form(
            step_id="user", data_schema=LINE_SCHEMA, errors=errors
        )

    async def async_step_direction(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: explicitly pick the direction of the line.

        Options are the destinations (final stops) reported by the line's
        vehicles right now; a stop ID can also be typed in directly
        (custom value).
        """
        errors: dict[str, str] = {}
        options = [
            SelectOptionDict(value=str(stop_id), label=_direction_label(stop))
            for stop_id, stop in sorted(
                self._directions.items(), key=lambda item: item[1]["name"].lower()
            )
        ]

        if user_input is not None:
            raw = str(user_input[CONF_DIRECTION]).strip().lstrip("→ ").strip()
            stop_id: int | None = None
            if raw.isdigit():
                stop_id = int(raw)
            else:
                matches = [
                    sid
                    for sid, stop in self._directions.items()
                    if stop["name"].lower() == raw.lower()
                ]
                if matches:
                    stop_id = matches[0]

            if stop_id is None:
                errors[CONF_DIRECTION] = "invalid_direction"
            else:
                await self.async_set_unique_id(f"{self._line}_{stop_id}")
                self._abort_if_unique_id_configured()
                stop_name = self._directions.get(stop_id, {}).get("name", str(stop_id))
                return self.async_create_entry(
                    title=f"Line {self._line} → {stop_name}",
                    data={
                        CONF_LINE: self._line,
                        CONF_STOP_ID: stop_id,
                        CONF_STOP_NAME: stop_name,
                    },
                )

        direction_schema = vol.Schema(
            {
                vol.Required(CONF_DIRECTION): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="direction", data_schema=direction_schema, errors=errors
        )
