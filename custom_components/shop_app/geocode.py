"""Turn carrier place names into rough coordinates with OpenStreetMap Nominatim.

Nominatim's usage policy asks for at most one request a second, an identifying
User-Agent, and caching. Every place is looked up once and the answer, found
or not, is kept in Home Assistant's storage, so a parcel sitting at the same
depot never triggers another lookup.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import (
    DOMAIN,
    GEOCODE_CACHE_SIZE,
    GEOCODE_MAX_PER_REFRESH,
    GEOCODE_URL,
    GEOCODE_USER_AGENT,
)

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=10)
_DATA_KEY = f"{DOMAIN}_geocoder"


class Geocoder:
    """Cached, rate-limited place lookups shared by every Shop account."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.geocode_cache")
        self._cache: dict[str, list[float] | None] | None = None
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    @staticmethod
    def _key(query: str, country: str | None) -> str:
        return f"{(country or '').lower()}|{query.strip().lower()}"

    async def _load(self) -> dict[str, list[float] | None]:
        if self._cache is None:
            stored = await self._store.async_load()
            self._cache = dict((stored or {}).get("places", {}))
        return self._cache

    def _save(self) -> None:
        cache = self._cache or {}
        if len(cache) > GEOCODE_CACHE_SIZE:  # keep the newest entries
            for key in list(cache)[: len(cache) - GEOCODE_CACHE_SIZE]:
                del cache[key]
        self._store.async_delay_save(lambda: {"places": cache}, 10)

    async def async_lookup_many(
        self, queries: list[tuple[str, str | None]]
    ) -> dict[tuple[str, str | None], tuple[float, float] | None]:
        """Look up (query, country code) pairs; cached answers cost nothing.

        At most GEOCODE_MAX_PER_REFRESH new places are fetched per call; the
        rest are left for the next refresh.
        """
        results: dict[tuple[str, str | None], tuple[float, float] | None] = {}
        async with self._lock:
            cache = await self._load()
            fetched = 0
            for query, country in dict.fromkeys(queries):
                key = self._key(query, country)
                if key in cache:
                    hit = cache[key]
                    results[(query, country)] = (hit[0], hit[1]) if hit else None
                    continue
                if fetched >= GEOCODE_MAX_PER_REFRESH:
                    continue
                fetched += 1
                try:
                    coord = await self._fetch(query, country)
                except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as err:
                    _LOGGER.debug("Geocoding %r failed: %s", query, err)
                    continue  # not cached: try again next refresh
                cache[key] = list(coord) if coord else None
                results[(query, country)] = coord
            if fetched:
                self._save()
        return results

    async def _fetch(self, query: str, country: str | None) -> tuple[float, float] | None:
        wait = 1.1 - (time.monotonic() - self._last_request)
        if wait > 0:
            await asyncio.sleep(wait)
        params = {"q": query, "format": "jsonv2", "limit": "1"}
        if country:
            # A bare place from a message: search the home country and rank
            # places near home first ("Hinckley" over somewhere far away).
            params["countrycodes"] = country.lower()
            lat, lon = self._hass.config.latitude, self._hass.config.longitude
            if lat is not None and lon is not None:
                params["viewbox"] = f"{lon - 2},{lat + 1.5},{lon + 2},{lat - 1.5}"
        session = async_get_clientsession(self._hass)
        try:
            async with session.get(
                GEOCODE_URL,
                params=params,
                headers={"User-Agent": GEOCODE_USER_AGENT},
                timeout=_TIMEOUT,
            ) as resp:
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        finally:
            self._last_request = time.monotonic()
        if not isinstance(data, list) or not data:
            _LOGGER.debug("No match for %r", query)
            return None
        return float(data[0]["lat"]), float(data[0]["lon"])


def get_geocoder(hass: HomeAssistant) -> Geocoder:
    """The one Geocoder for this Home Assistant instance."""
    if _DATA_KEY not in hass.data:
        hass.data[_DATA_KEY] = Geocoder(hass)
    return hass.data[_DATA_KEY]
