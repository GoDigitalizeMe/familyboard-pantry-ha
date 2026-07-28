"""WebSocket API for the Familyboard Pantry card.

Field limits on every write command below mirror the discipline applied to
familyboard-whiteboard's save_board after its stored-XSS fix: these
commands are reachable by any authenticated (not just admin) HA user, and
the values get rendered back into the card's DOM, so they're bounded and
type-checked here rather than trusted as opaque strings.
"""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .const import CONF_DEFAULT_LOCATION_ID, CONF_DEFAULT_QU_ID, DOMAIN, LOCATION_BARCODE_PREFIX
from .grocy_client import GrocyError

_BARCODE = vol.All(str, vol.Length(min=1, max=64))
_LABEL = vol.All(str, vol.Length(min=1, max=100))


def _coordinator(hass: HomeAssistant, config_entry_id: str):
    return hass.data.get(DOMAIN, {}).get("coordinators", {}).get(config_entry_id)


def _client(hass: HomeAssistant, config_entry_id: str):
    return hass.data.get(DOMAIN, {}).get("clients", {}).get(config_entry_id)


@websocket_api.websocket_command(
    {vol.Required("type"): "familyboard_pantry/get_stock", vol.Required("config_entry_id"): str}
)
@websocket_api.async_response
async def ws_get_stock(hass: HomeAssistant, connection, msg) -> None:
    coordinator = _coordinator(hass, msg["config_entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return
    connection.send_result(msg["id"], coordinator.data)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "familyboard_pantry/lookup_barcode",
        vol.Required("config_entry_id"): str,
        vol.Required("barcode"): _BARCODE,
    }
)
@websocket_api.async_response
async def ws_lookup_barcode(hass: HomeAssistant, connection, msg) -> None:
    coordinator = _coordinator(hass, msg["config_entry_id"])
    client = _client(hass, msg["config_entry_id"])
    if coordinator is None or client is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return

    barcode = msg["barcode"]

    if barcode.startswith(LOCATION_BARCODE_PREFIX):
        location = coordinator.data.get("location_barcodes", {}).get(barcode) if coordinator.data else None
        if location is not None:
            connection.send_result(
                msg["id"],
                {"type": "location", "barcode": barcode, **location},
            )
        else:
            connection.send_result(msg["id"], {"type": "unknown_location", "barcode": barcode})
        return

    try:
        product = await client.async_get_product_by_barcode(barcode)
    except GrocyError as err:
        connection.send_error(msg["id"], "grocy_error", str(err))
        return

    if product is not None:
        connection.send_result(msg["id"], {"type": "product", "barcode": barcode, "product": product})
    else:
        connection.send_result(msg["id"], {"type": "unknown", "barcode": barcode})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "familyboard_pantry/lookup_openfoodfacts",
        vol.Required("config_entry_id"): str,
        vol.Required("barcode"): _BARCODE,
    }
)
@websocket_api.async_response
async def ws_lookup_openfoodfacts(hass: HomeAssistant, connection, msg) -> None:
    client = _client(hass, msg["config_entry_id"])
    if client is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return
    result = await client.async_lookup_openfoodfacts(msg["barcode"])
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "familyboard_pantry/book_stock",
        vol.Required("config_entry_id"): str,
        vol.Required("product_id"): int,
        vol.Required("amount"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=100000)),
        vol.Required("location_id"): int,
        vol.Optional("best_before_date"): vol.Any(None, str),
    }
)
@websocket_api.async_response
async def ws_book_stock(hass: HomeAssistant, connection, msg) -> None:
    coordinator = _coordinator(hass, msg["config_entry_id"])
    client = _client(hass, msg["config_entry_id"])
    if coordinator is None or client is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return
    try:
        result = await client.async_add_stock(
            msg["product_id"],
            msg["amount"],
            msg["location_id"],
            msg.get("best_before_date"),
        )
    except GrocyError as err:
        connection.send_error(msg["id"], "grocy_error", str(err))
        return
    await coordinator.async_request_refresh()
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "familyboard_pantry/create_product",
        vol.Required("config_entry_id"): str,
        vol.Required("name"): _LABEL,
        vol.Optional("location_id"): int,
        vol.Optional("qu_id_purchase"): int,
        vol.Optional("qu_id_stock"): int,
        vol.Optional("barcode"): _BARCODE,
    }
)
@websocket_api.async_response
async def ws_create_product(hass: HomeAssistant, connection, msg) -> None:
    coordinator = _coordinator(hass, msg["config_entry_id"])
    client = _client(hass, msg["config_entry_id"])
    if coordinator is None or client is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return

    # The card only ever needs to supply a name (+ optional barcode) - the
    # product-level location/quantity-unit defaults it doesn't know about
    # (and shouldn't need to) come straight from this board's own config.
    entry_data = coordinator.entry.data
    location_id = msg.get("location_id", entry_data.get(CONF_DEFAULT_LOCATION_ID))
    qu_id = msg.get("qu_id_purchase", entry_data.get(CONF_DEFAULT_QU_ID))
    qu_id_stock = msg.get("qu_id_stock", qu_id)

    try:
        product_id = await client.async_create_product(
            {
                "name": msg["name"],
                "location_id": location_id,
                "qu_id_purchase": qu_id,
                "qu_id_stock": qu_id_stock,
            }
        )
        if msg.get("barcode"):
            await client.async_add_product_barcode(product_id, msg["barcode"])
    except GrocyError as err:
        connection.send_error(msg["id"], "grocy_error", str(err))
        return
    await coordinator.async_request_refresh()
    connection.send_result(msg["id"], {"product_id": product_id})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "familyboard_pantry/register_location_barcode",
        vol.Required("config_entry_id"): str,
        vol.Required("barcode"): _BARCODE,
        vol.Required("location_id"): int,
        vol.Required("label"): _LABEL,
    }
)
@websocket_api.async_response
async def ws_register_location_barcode(hass: HomeAssistant, connection, msg) -> None:
    coordinator = _coordinator(hass, msg["config_entry_id"])
    store = hass.data.get(DOMAIN, {}).get("store")
    if coordinator is None or store is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return
    entry = await store.async_register_location_barcode(
        msg["barcode"], msg["location_id"], msg["label"]
    )
    coordinator.patch_location_barcodes(store.location_barcodes())
    connection.send_result(msg["id"], entry)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "familyboard_pantry/forget_location_barcode",
        vol.Required("config_entry_id"): str,
        vol.Required("barcode"): _BARCODE,
    }
)
@websocket_api.async_response
async def ws_forget_location_barcode(hass: HomeAssistant, connection, msg) -> None:
    coordinator = _coordinator(hass, msg["config_entry_id"])
    store = hass.data.get(DOMAIN, {}).get("store")
    if coordinator is None or store is None:
        connection.send_error(msg["id"], "not_found", "Unknown Familyboard Pantry config entry")
        return
    await store.async_forget_location_barcode(msg["barcode"])
    coordinator.patch_location_barcodes(store.location_barcodes())
    connection.send_result(msg["id"], {"barcode": msg["barcode"]})


def async_setup_websocket_api(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_get_stock)
    websocket_api.async_register_command(hass, ws_lookup_barcode)
    websocket_api.async_register_command(hass, ws_lookup_openfoodfacts)
    websocket_api.async_register_command(hass, ws_book_stock)
    websocket_api.async_register_command(hass, ws_create_product)
    websocket_api.async_register_command(hass, ws_register_location_barcode)
    websocket_api.async_register_command(hass, ws_forget_location_barcode)
