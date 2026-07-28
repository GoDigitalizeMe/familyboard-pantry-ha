"""Data update coordinator for Familyboard Pantry.

Unlike the Planner/Tasks coordinators, this integration has no self-owned
HA entity and no other HA integration to poll - its only data source is the
Grocy REST API. Grocy's current stock is therefore the fatal primary source
(if we can't read it, this integration has nothing to show, so
UpdateFailed -> ConfigEntryNotReady is correct); Grocy's locations list is a
graceful secondary source that only enriches the UI (filter chips, the
admin-mode location dropdown) and degrades to the last-known list rather
than failing the whole refresh.
"""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_EXPIRING_SOON_DAYS,
    DEFAULT_EXPIRING_SOON_DAYS,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    GROCY_NEVER_EXPIRES_DATE,
)
from .grocy_client import GrocyClient, GrocyError
from .storage import FamilyboardPantryStore

_LOGGER = logging.getLogger(__name__)


class FamilyboardPantryCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch Grocy stock/locations and merge in the location-barcode registry."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: GrocyClient,
        store: FamilyboardPantryStore,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(minutes=DEFAULT_SCAN_INTERVAL_MINUTES),
        )
        self.entry = entry
        self._client = client
        self._store = store

    async def _async_update_data(self) -> dict[str, Any]:
        _LOGGER.debug("Refreshing pantry %s", self.entry.entry_id)

        # FATAL: Grocy stock is the only reason this integration exists.
        try:
            stock_entries = await self._client.async_get_stock_entries()
        except GrocyError as err:
            raise UpdateFailed(f"Could not read stock from Grocy: {err}") from err

        # GRACEFUL: locations enrich the UI but a transient failure
        # shouldn't take the whole board down - keep the last-known list.
        try:
            locations = await self._client.async_get_locations()
        except GrocyError as err:
            _LOGGER.warning("Could not refresh Grocy locations, keeping previous: %s", err)
            locations = (self.data or {}).get("locations", [])

        location_barcodes = self._store.location_barcodes()
        barcodes_by_location: dict[Any, list[dict[str, str]]] = {}
        for barcode, info in location_barcodes.items():
            barcodes_by_location.setdefault(info["location_id"], []).append(
                {"barcode": barcode, "label": info["label"]}
            )

        expiring_soon_days = self.entry.data.get(CONF_EXPIRING_SOON_DAYS, DEFAULT_EXPIRING_SOON_DAYS)
        cutoff = dt_util.now().date() + timedelta(days=expiring_soon_days)
        today = dt_util.now().date()

        stock: list[dict[str, Any]] = []
        for stock_entry in stock_entries:
            bbd_str = stock_entry.get("best_before_date")
            never_expires = bbd_str == GROCY_NEVER_EXPIRES_DATE
            bbd = dt_util.parse_date(bbd_str) if bbd_str and not never_expires else None
            stock.append(
                {
                    **stock_entry,
                    "expiring_soon": bool(bbd) and bbd <= cutoff,
                    "overdue": bool(bbd) and bbd < today,
                    "location_barcodes": barcodes_by_location.get(
                        stock_entry.get("location_id"), []
                    ),
                }
            )

        return {
            "stock": stock,
            "locations": locations,
            "location_barcodes": location_barcodes,
            "expiring_soon_days": expiring_soon_days,
            "last_synced": dt_util.utcnow().isoformat(),
        }

    def patch_location_barcodes(self, location_barcodes: dict[str, Any]) -> None:
        """Reflect a storage-only mutation immediately, without a wasted
        Grocy round-trip - called after register/forget_location_barcode.
        """
        if self.data is None:
            return
        self.async_set_updated_data({**self.data, "location_barcodes": location_barcodes})
