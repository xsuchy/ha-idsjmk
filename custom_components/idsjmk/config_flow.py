"""Config flow for the IDSJMK integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import IdsjmkApiClient, IdsjmkApiError
from .const import CONF_LINE, CONF_STOP_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_LINE): str,
        vol.Required(CONF_STOP_ID): int,
    }
)


async def _validate_line(hass: HomeAssistant, line: int) -> str | None:
    """Validate the line number against the IDSJMK API.

    Returns an error key, or None when the line exists.
    """
    client = IdsjmkApiClient(async_get_clientsession(hass))
    try:
        state = await client.async_get_line_state(line)
    except IdsjmkApiError:
        return "cannot_connect"
    if state.get("lineId") != line:
        return "invalid_line"
    return None


class IdsjmkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for IDSJMK."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step: ask for line number and bus stop."""
        errors: dict[str, str] = {}

        if user_input is not None:
            line_raw = str(user_input[CONF_LINE]).strip()
            stop_id = user_input[CONF_STOP_ID]

            if not line_raw.isdigit():
                errors[CONF_LINE] = "invalid_line"
            else:
                line = int(line_raw)
                await self.async_set_unique_id(f"{line}_{stop_id}")
                self._abort_if_unique_id_configured()

                error = await _validate_line(self.hass, line)
                if error is not None:
                    errors["base"] = error
                else:
                    return self.async_create_entry(
                        title=f"Bus {line} – stop {stop_id}",
                        data={CONF_LINE: line, CONF_STOP_ID: stop_id},
                    )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )
