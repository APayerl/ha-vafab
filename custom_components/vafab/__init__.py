"""VAFAB Miljö – sophämtningsschema för Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from homeassistant.helpers.storage import Store

from .const import CONF_BUILDING_ID, STORAGE_VERSION
from .coordinator import VafabConfigEntry, VafabCoordinator, storage_key

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: VafabConfigEntry) -> bool:
    """Sätt upp en instans (en adress) av integrationen."""
    coordinator = VafabCoordinator(hass, entry)
    await coordinator.async_initialize()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Ta bort en instans."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Rensa sparade data när en adress tas bort."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.data[CONF_BUILDING_ID])).async_remove()
