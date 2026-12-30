"""The IDSJMK integration."""

from __future__ import annotations

from awesomeversion import AwesomeVersion
from awesomeversion.exceptions import AwesomeVersionException

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import IdsjmkApiClient
from .const import CONF_LINE, DOMAIN
from .coordinator import IdsjmkDataUpdateCoordinator

PLATFORMS = [Platform.SENSOR]


def _remove_device_with_invalid_sw_version(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove a stale IDSJMK device whose stored sw_version is not a valid version.

    HA's device registry raises AwesomeVersionCompareException when a new,
    valid sw_version is compared against an invalid stored one, which makes
    adding the sensor entity fail. Removing the poisoned entry lets the
    registry recreate the device cleanly (with name and sw_version).
    """
    line = int(entry.data[CONF_LINE])
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_identifier((DOMAIN, str(line)), entry.entry_id)
    if device is None or device.sw_version is None:
        if device is not None:
            registry.async_remove_device(device.id)
        return
    try:
        AwesomeVersion(str(device.sw_version))
    except AwesomeVersionException:
        registry.async_remove_device(device.id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up IDSJMK from a config entry."""
    line = int(entry.data[CONF_LINE])
    client = IdsjmkApiClient(async_get_clientsession(hass))
    coordinator = IdsjmkDataUpdateCoordinator(hass, client, line)
    await coordinator.async_config_entry_first_refresh()

    _remove_device_with_invalid_sw_version(hass, entry)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
