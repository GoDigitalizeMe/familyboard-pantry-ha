"""Thin async REST client for Grocy.

Grocy's API surface used here is documented at `<base_url>/api/openapi`
on any live Grocy instance. Several field names below (particularly the
required fields for creating a product, and whether /api/stock/entries
exists on the installed Grocy version) are marked NOT VERIFIED because no
live Grocy instance was available while writing this - verify against a
real instance's Swagger UI before relying on them, and adjust here if the
actual shape differs.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import aiohttp_client

_LOGGER = logging.getLogger(__name__)

_REQUEST_TIMEOUT_SECONDS = 15


class GrocyError(HomeAssistantError):
    """Base error talking to Grocy."""


class GrocyAuthError(GrocyError):
    """Grocy rejected the API key."""


class GrocyConnectionError(GrocyError):
    """Grocy could not be reached at all."""


class GrocyClient:
    """Minimal async wrapper around the parts of Grocy's REST API we need."""

    def __init__(
        self, hass: HomeAssistant, base_url: str, api_key: str, verify_ssl: bool = True
    ) -> None:
        self._hass = hass
        self._base_url = base_url.rstrip("/")
        self._headers = {"GROCY-API-KEY": api_key, "accept": "application/json"}
        self._verify_ssl = verify_ssl

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        session = aiohttp_client.async_get_clientsession(self._hass, verify_ssl=self._verify_ssl)
        try:
            async with asyncio.timeout(_REQUEST_TIMEOUT_SECONDS):
                async with session.request(
                    method, f"{self._base_url}{path}", headers=self._headers, **kwargs
                ) as resp:
                    if resp.status == 401:
                        raise GrocyAuthError("Grocy rejected the configured API key")
                    if resp.status == 404:
                        return None
                    resp.raise_for_status()
                    if resp.content_length == 0:
                        return None
                    return await resp.json()
        except TimeoutError as err:
            raise GrocyConnectionError(f"Timed out reaching Grocy at {self._base_url}") from err
        except aiohttp.ClientError as err:
            raise GrocyConnectionError(f"Could not reach Grocy at {self._base_url}: {err}") from err

    # -- Read ---------------------------------------------------------------

    async def async_get_locations(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/objects/locations") or []

    async def async_get_quantity_units(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/objects/quantity_units") or []

    async def async_get_stock_entries(self) -> list[dict[str, Any]]:
        # NOT VERIFIED: whether /api/stock/entries exists as a single flat
        # call on the installed Grocy version. If it 404s, fall back to
        # /api/stock (aggregated, no per-entry location/best-before) - see
        # coordinator.py for how a missing per-entry breakdown degrades.
        entries = await self._request("GET", "/api/stock/entries")
        if entries is not None:
            return entries
        _LOGGER.debug("/api/stock/entries not available, falling back to /api/stock")
        return await self.async_get_stock_overview()

    async def async_get_stock_overview(self) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/stock") or []

    async def async_get_product_by_barcode(self, barcode: str) -> dict[str, Any] | None:
        return await self._request("GET", f"/api/stock/products/by-barcode/{barcode}")

    # -- Write ----------------------------------------------------------------

    async def async_create_product(self, data: dict[str, Any]) -> int:
        # NOT VERIFIED: exact required fields. `data` must be built by the
        # caller using the config entry's default_location_id/default_qu_id
        # as a safe fallback for whatever turns out to be mandatory.
        result = await self._request("POST", "/api/objects/products", json=data)
        return int(result["created_object_id"])

    async def async_add_product_barcode(
        self, product_id: int, barcode: str, qu_id: int | None = None
    ) -> None:
        # NOT VERIFIED: modern Grocy uses a product_barcodes join table (a
        # product can have several barcodes); older versions had a single
        # `barcode` field directly on the product object instead.
        payload: dict[str, Any] = {"product_id": product_id, "barcode": barcode}
        if qu_id is not None:
            payload["qu_id"] = qu_id
        await self._request("POST", "/api/objects/product_barcodes", json=payload)

    async def async_add_stock(
        self,
        product_id: int,
        amount: float,
        location_id: int,
        best_before_date: str | None,
        price: float | None = None,
    ) -> dict[str, Any]:
        # NOT VERIFIED: exact body contract (transaction_type requirement/
        # enum values, whether purchased_date defaults to "today" if
        # omitted).
        payload: dict[str, Any] = {
            "amount": amount,
            "location_id": location_id,
            "transaction_type": "purchase",
        }
        if best_before_date:
            payload["best_before_date"] = best_before_date
        if price is not None:
            payload["price"] = price
        return await self._request(
            "POST", f"/api/stock/products/{product_id}/add", json=payload
        ) or {}

    # -- OpenFoodFacts (not Grocy) --------------------------------------------

    async def async_lookup_openfoodfacts(self, barcode: str) -> dict[str, Any] | None:
        """Look up a barcode via the public OpenFoodFacts API directly.

        Deliberately bypasses Grocy's own OpenFoodFacts integration, which
        depends on an admin-side toggle inside Grocy we can't rely on and
        whose standalone REST shape isn't reliably known. Calling OFF
        directly is simpler and doesn't depend on any Grocy-side setting.
        """
        session = aiohttp_client.async_get_clientsession(self._hass)
        url = (
            f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
            "?fields=product_name,brands,image_url"
        )
        try:
            async with asyncio.timeout(_REQUEST_TIMEOUT_SECONDS):
                async with session.get(url) as resp:
                    if resp.status != 200:
                        return None
                    data = await resp.json()
        except (TimeoutError, aiohttp.ClientError) as err:
            _LOGGER.debug("OpenFoodFacts lookup failed for %s: %s", barcode, err)
            return None

        if data.get("status") != 1:
            return None
        product = data.get("product") or {}
        return {
            "name": product.get("product_name"),
            "brand": product.get("brands"),
            "image_url": product.get("image_url"),
        }
