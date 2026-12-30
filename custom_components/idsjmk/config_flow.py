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
from .const import (
    CONF_DIRECTION,
    CONF_DIRECTION_ID,
    CONF_DIRECTION_NAME,
    CONF_LINE,
    CONF_STOP,
    CONF_STOP_ID,
    CONF_STOP_NAME,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

LINE_SCHEMA = vol.Schema({vol.Required(CONF_LINE): str})


def _directions_from_line_state(state: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Directions of a line: distinct destination stops (id -> {name, zone})."""
    directions: dict[int, dict[str, Any]] = {}
    for car in state.get("cars", []):
        stop = car.get("finalStop") or {}
        stop_id = stop.get("id")
        name = stop.get("fullName") or stop.get("chapsName")
        if stop_id is not None and name:
            directions.setdefault(stop_id, {"name": name, "zone": stop.get("zone")})
    return directions


def _stops_for_direction(
    state: dict[str, Any], direction_id: int
) -> dict[int, dict[str, Any]]:
    """Stops reported by the vehicles heading in the given direction."""
    stops: dict[int, dict[str, Any]] = {}
    for car in state.get("cars", []):
        if (car.get("finalStop") or {}).get("id") != direction_id:
            continue
        for key in ("finalStop", "lastStop"):
            stop = car.get(key) or {}
            stop_id = stop.get("id")
            name = stop.get("fullName") or stop.get("chapsName")
            if stop_id is not None and name:
                stops.setdefault(stop_id, {"name": name, "zone": stop.get("zone")})
    return stops


def _label(stop: dict[str, Any], arrow: bool = False) -> str:
    """Human-readable label for a dropdown option."""
    label = ("→ " if arrow else "") + stop["name"]
    if stop.get("zone") is not None:
        label += f" (zone {stop['zone']})"
    return label


def _resolve(raw: str, catalog: dict[int, dict[str, Any]]) -> int | None:
    """Resolve a dropdown value: stop ID as digits, or exact (ci) name match."""
    raw = raw.strip().lstrip("→ ").strip()
    if raw.isdigit():
        return int(raw)
    matches = [
        sid for sid, stop in catalog.items() if stop["name"].lower() == raw.lower()
    ]
    return matches[0] if matches else None


class IdsjmkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for IDSJMK: line -> direction -> stop."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._line: int | None = None
        self._state: dict[str, Any] = {}
        self._directions: dict[int, dict[str, Any]] = {}
        self._direction_id: int | None = None
        self._direction_name: str | None = None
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
                        self._state = state
                        self._directions = _directions_from_line_state(state)
                        return await self.async_step_direction()

        return self.async_show_form(
            step_id="user", data_schema=LINE_SCHEMA, errors=errors
        )

    async def async_step_direction(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: explicitly pick the direction (destination stop) of the line."""
        errors: dict[str, str] = {}
        options = [
            SelectOptionDict(value=str(stop_id), label=_label(stop, arrow=True))
            for stop_id, stop in sorted(
                self._directions.items(), key=lambda item: item[1]["name"].lower()
            )
        ]

        if user_input is not None:
            direction_id = _resolve(str(user_input[CONF_DIRECTION]), self._directions)
            if direction_id is None:
                errors[CONF_DIRECTION] = "invalid_direction"
            else:
                self._direction_id = direction_id
                self._direction_name = self._directions.get(direction_id, {}).get(
                    "name", str(direction_id)
                )
                self._stops = _stops_for_direction(self._state, direction_id)
                return await self.async_step_stop()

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

    async def async_step_stop(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: pick the bus stop among those reported in the chosen direction.

        The direction's destination is preselected; a stop ID can also be
        typed in directly (custom value).
        """
        errors: dict[str, str] = {}
        options = [
            SelectOptionDict(value=str(stop_id), label=_label(stop))
            for stop_id, stop in sorted(
                self._stops.items(), key=lambda item: item[1]["name"].lower()
            )
        ]

        if user_input is not None:
            stop_id = _resolve(str(user_input[CONF_STOP]), self._stops)
            if stop_id is None:
                errors[CONF_STOP] = "invalid_stop"
            else:
                await self.async_set_unique_id(f"{self._line}_{stop_id}")
                self._abort_if_unique_id_configured()
                stop_name = self._stops.get(stop_id, {}).get("name", str(stop_id))
                return self.async_create_entry(
                    title=f"Line {self._line} → {self._direction_name} – {stop_name}",
                    data={
                        CONF_LINE: self._line,
                        CONF_DIRECTION_ID: self._direction_id,
                        CONF_DIRECTION_NAME: self._direction_name,
                        CONF_STOP_ID: stop_id,
                        CONF_STOP_NAME: stop_name,
                    },
                )

        stop_schema = vol.Schema(
            {
                vol.Required(
                    CONF_STOP, default=str(self._direction_id)
                ): SelectSelector(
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
