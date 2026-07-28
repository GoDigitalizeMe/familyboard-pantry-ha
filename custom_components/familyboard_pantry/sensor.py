"""Sensor platform for Familyboard Pantry.

Exposes a lightweight entity per pantry (expiring-soon item count + location
metadata) that the frontend card uses as its anchor: it reads
`config_entry_id` from the attributes and then fetches the full stock list
on demand via the WebSocket API in websocket_api.py.
"""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FamilyboardPantryCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: FamilyboardPantryCoordinator = hass.data[DOMAIN]["coordinators"][entry.entry_id]
    async_add_entities([FamilyboardPantrySensor(coordinator, entry)])


class FamilyboardPantrySensor(CoordinatorEntity[FamilyboardPantryCoordinator], SensorEntity):
    """Represents one pantry (Grocy stock + a location-barcode registry)."""

    _attr_has_entity_name = True
    _attr_name = "Vorrat"
    _attr_icon = "mdi:archive-outline"

    def __init__(self, coordinator: FamilyboardPantryCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_expiring_soon"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Familyboard Pantry",
            model="Vorratskammer",
        )

    @property
    def native_value(self) -> int:
        # Platforms are set up before the coordinator's first refresh
        # completes, so this entity's initial state can be computed while
        # coordinator.data is still None - guard it (see familyboard-tasks
        # v1.0.3 for the production bug this class of mistake caused).
        data = self.coordinator.data or {}
        return len([e for e in data.get("stock", []) if e.get("expiring_soon")])

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data or {}
        return {
            "config_entry_id": self._entry.entry_id,
            "locations": data.get("locations", []),
            "expiring_soon_days": data.get("expiring_soon_days"),
            "last_synced": data.get("last_synced"),
        }
