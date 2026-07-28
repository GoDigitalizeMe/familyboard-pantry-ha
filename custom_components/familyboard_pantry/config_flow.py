"""Config flow for the Familyboard Pantry integration.

Two steps: first the Grocy connection itself (base URL + API key), validated
live before the entry is created; then two Grocy-side defaults (a fallback
storage location and quantity unit) used whenever a new product gets
quick-added from an unrecognized barcode scan.

Location *barcodes* (the printed labels glued to shelves) are deliberately
NOT configured here - they get registered incrementally over time via the
card's admin mode (see storage.py / websocket_api.py), not once at setup.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_API_KEY,
    CONF_BASE_URL,
    CONF_DEFAULT_LOCATION_ID,
    CONF_DEFAULT_QU_ID,
    CONF_EXPIRING_SOON_DAYS,
    CONF_VERIFY_SSL,
    DEFAULT_EXPIRING_SOON_DAYS,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
)
from .grocy_client import GrocyAuthError, GrocyClient, GrocyConnectionError

_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BASE_URL): str,
        vol.Required(CONF_API_KEY): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
        vol.Required(CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL): selector.BooleanSelector(),
    }
)


def _defaults_schema(
    locations: list[dict[str, Any]],
    quantity_units: list[dict[str, Any]],
    defaults: dict[str, Any],
) -> vol.Schema:
    location_options = {loc["id"]: loc["name"] for loc in locations}
    qu_options = {qu["id"]: qu["name"] for qu in quantity_units}
    return vol.Schema(
        {
            vol.Required(
                CONF_DEFAULT_LOCATION_ID, default=defaults.get(CONF_DEFAULT_LOCATION_ID)
            ): vol.In(location_options),
            vol.Required(
                CONF_DEFAULT_QU_ID, default=defaults.get(CONF_DEFAULT_QU_ID)
            ): vol.In(qu_options),
            vol.Required(
                CONF_EXPIRING_SOON_DAYS,
                default=defaults.get(CONF_EXPIRING_SOON_DAYS, DEFAULT_EXPIRING_SOON_DAYS),
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=90)),
        }
    )


class FamilyboardPantryConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Familyboard Pantry."""

    VERSION = 1

    def __init__(self) -> None:
        self._connection: dict[str, Any] = {}
        self._locations: list[dict[str, Any]] = []
        self._quantity_units: list[dict[str, Any]] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = GrocyClient(
                self.hass,
                user_input[CONF_BASE_URL],
                user_input[CONF_API_KEY],
                user_input[CONF_VERIFY_SSL],
            )
            try:
                self._locations = await client.async_get_locations()
                self._quantity_units = await client.async_get_quantity_units()
            except GrocyAuthError:
                errors["base"] = "invalid_auth"
            except GrocyConnectionError:
                errors["base"] = "cannot_connect"

            if not errors:
                await self.async_set_unique_id(user_input[CONF_BASE_URL].rstrip("/"))
                self._abort_if_unique_id_configured()
                self._connection = dict(user_input)
                return await self.async_step_defaults()

        return self.async_show_form(step_id="user", data_schema=_USER_SCHEMA, errors=errors)

    async def async_step_defaults(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="Familienboard Vorrat",
                data={**self._connection, **user_input},
            )

        return self.async_show_form(
            step_id="defaults",
            data_schema=_defaults_schema(self._locations, self._quantity_units, {}),
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> FamilyboardPantryOptionsFlow:
        return FamilyboardPantryOptionsFlow(config_entry)


class FamilyboardPantryOptionsFlow(config_entries.OptionsFlow):
    """Allow editing the Grocy connection and defaults of an existing pantry."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry
        self._connection: dict[str, Any] = {}
        self._locations: list[dict[str, Any]] = []
        self._quantity_units: list[dict[str, Any]] = []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = GrocyClient(
                self.hass,
                user_input[CONF_BASE_URL],
                user_input[CONF_API_KEY],
                user_input[CONF_VERIFY_SSL],
            )
            try:
                self._locations = await client.async_get_locations()
                self._quantity_units = await client.async_get_quantity_units()
            except GrocyAuthError:
                errors["base"] = "invalid_auth"
            except GrocyConnectionError:
                errors["base"] = "cannot_connect"

            if not errors:
                self._connection = dict(user_input)
                return await self.async_step_defaults()

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_BASE_URL, default=self._config_entry.data.get(CONF_BASE_URL)
                ): str,
                vol.Required(
                    CONF_API_KEY, default=self._config_entry.data.get(CONF_API_KEY)
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Required(
                    CONF_VERIFY_SSL,
                    default=self._config_entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

    async def async_step_defaults(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            new_data = {**self._config_entry.data, **self._connection, **user_input}
            self.hass.config_entries.async_update_entry(self._config_entry, data=new_data)
            return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="defaults",
            data_schema=_defaults_schema(
                self._locations, self._quantity_units, self._config_entry.data
            ),
        )
