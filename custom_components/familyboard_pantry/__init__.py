"""The Familyboard Pantry integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_BASE_URL, CONF_VERIFY_SSL, DOMAIN, PLATFORMS
from .coordinator import FamilyboardPantryCoordinator
from .grocy_client import GrocyClient
from .storage import FamilyboardPantryStore
from .websocket_api import async_setup_websocket_api


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    store = FamilyboardPantryStore(hass)
    await store.async_load()
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN]["store"] = store
    hass.data[DOMAIN].setdefault("coordinators", {})
    hass.data[DOMAIN].setdefault("clients", {})

    async_setup_websocket_api(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = GrocyClient(
        hass,
        entry.data[CONF_BASE_URL],
        entry.data[CONF_API_KEY],
        entry.data[CONF_VERIFY_SSL],
    )
    store: FamilyboardPantryStore = hass.data[DOMAIN]["store"]
    coordinator = FamilyboardPantryCoordinator(hass, entry, client, store)
    hass.data[DOMAIN]["coordinators"][entry.entry_id] = coordinator
    hass.data[DOMAIN]["clients"][entry.entry_id] = client

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.async_config_entry_first_refresh()

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN]["coordinators"].pop(entry.entry_id, None)
        hass.data[DOMAIN]["clients"].pop(entry.entry_id, None)
    return unload_ok
