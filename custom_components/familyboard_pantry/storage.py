"""Persistent storage for the Familyboard Pantry location-barcode registry.

Grocy has no concept of "a storage location has its own scannable barcode" -
its locations are just a named list you can optionally assign per stock
booking. That mapping (a printed barcode string -> a Grocy location_id) is
invented and owned entirely by this integration, since it has no natural
Grocy or Home Assistant entity to live on. Unlike the rest of a board's
config, locations get registered incrementally over time as shelves get
labeled, so this deliberately isn't part of config_flow - it's populated via
the card's admin mode instead (see websocket_api.py).
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import STORAGE_KEY, STORAGE_VERSION


class FamilyboardPantryStore:
    """Wraps a single HA Store instance holding the location-barcode registry."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, Any] = {"location_barcodes": {}}

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self._data = data
            self._data.setdefault("location_barcodes", {})

    def location_barcodes(self) -> dict[str, dict[str, Any]]:
        return dict(self._data["location_barcodes"])

    def location_for_barcode(self, barcode: str) -> dict[str, Any] | None:
        return self._data["location_barcodes"].get(barcode)

    async def async_register_location_barcode(
        self, barcode: str, location_id: int, label: str
    ) -> dict[str, Any]:
        entry = {
            "location_id": location_id,
            "label": label,
            "created_at": dt_util.utcnow().isoformat(),
        }
        self._data["location_barcodes"][barcode] = entry
        await self._store.async_save(self._data)
        return entry

    async def async_forget_location_barcode(self, barcode: str) -> None:
        if self._data["location_barcodes"].pop(barcode, None) is not None:
            await self._store.async_save(self._data)
