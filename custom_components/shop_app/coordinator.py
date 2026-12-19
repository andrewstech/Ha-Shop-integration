"""Data update coordinator for Shop."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ShopAuthError, ShopClient, ShopData, ShopError
from .geocode import get_geocoder
from .const import (
    CONF_APPROXIMATE_LOCATIONS,
    CONF_COOKIE,
    CONF_SCAN_INTERVAL,
    DEFAULT_APPROXIMATE_LOCATIONS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MANUAL_REFRESH_COOLDOWN,
)

_LOGGER = logging.getLogger(__name__)

type ShopConfigEntry = ConfigEntry[ShopCoordinator]


class ShopCoordinator(DataUpdateCoordinator[ShopData]):
    """Polls shop.com and keeps the stored cookie in step with Shop's rotations."""

    config_entry: ShopConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ShopConfigEntry, client: ShopClient
    ) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes),
            # Manual refreshes (button, action, card) run at once, but repeated
            # presses within 30 s are merged into one request to Shop.
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=MANUAL_REFRESH_COOLDOWN, immediate=True
            ),
        )
        self.client = client
        self.last_success: datetime | None = None
        self._previous_parcels: dict[str, tuple[str | None, str | None, tuple[str, ...]]] = {}
        self._has_polled = False
        # The approximate-locations setting the last update ran with.
        self.approximate_used: bool | None = None

    async def _async_update_data(self) -> ShopData:
        try:
            data = await self.client.async_fetch()
        except ShopAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ShopError as err:
            raise UpdateFailed(str(err)) from err
        finally:
            self._persist_cookies()
        self.last_success = dt_util.utcnow()
        self.approximate_used = self.approximate_locations
        if self.approximate_used:
            await self._async_approximate_locations(data)
        self._fire_parcel_events(data)
        return data

    @property
    def approximate_locations(self) -> bool:
        """Whether to guess map pins from place names in tracking text."""
        return self.config_entry.options.get(
            CONF_APPROXIMATE_LOCATIONS, DEFAULT_APPROXIMATE_LOCATIONS
        )

    def _fire_parcel_events(self, data: ShopData) -> None:
        """Fire account-scoped events when a parcel changes state."""
        parcels = {parcel.id: parcel for parcel in [*data.active, *data.recent]}
        for parcel_id, parcel in parcels.items():
            previous = self._previous_parcels.get(parcel_id)
            if not self._has_polled:
                continue
            if previous is None:
                self.hass.bus.async_fire(
                    f"{DOMAIN}_parcel_added",
                    {
                        "config_entry_id": self.config_entry.entry_id,
                        "account": self.config_entry.title,
                        "parcel": parcel.as_dict(),
                    },
                )
                continue

            old_status, old_step, old_exceptions = previous
            new_exceptions = tuple(parcel.exceptions)
            payload = {
                "config_entry_id": self.config_entry.entry_id,
                "account": self.config_entry.title,
                "previous_status": old_status,
                "previous_step": old_step,
                "parcel": parcel.as_dict(),
            }
            if old_status != parcel.status or old_step != parcel.step:
                self.hass.bus.async_fire(f"{DOMAIN}_parcel_status_changed", payload)
            if old_status != "DELIVERED" and parcel.status == "DELIVERED":
                self.hass.bus.async_fire(f"{DOMAIN}_parcel_delivered", payload)
            if old_step != "OUT_FOR_DELIVERY" and parcel.step == "OUT_FOR_DELIVERY":
                self.hass.bus.async_fire(
                    f"{DOMAIN}_parcel_out_for_delivery", payload
                )
            if set(old_exceptions) != set(new_exceptions) and new_exceptions:
                self.hass.bus.async_fire(f"{DOMAIN}_parcel_problem", payload)

        self._previous_parcels = {
            parcel_id: (parcel.status, parcel.step, tuple(parcel.exceptions))
            for parcel_id, parcel in parcels.items()
        }
        self._has_polled = True

    async def _async_approximate_locations(self, data: ShopData) -> None:
        """Pin parcels with no coordinates at the place their tracking names.

        Best effort: a failed or empty lookup just leaves the parcel off the map.
        """
        country = self.hass.config.country
        wanted = [
            p for p in data.active if p.latitude is None and p.place_query
        ]
        if not wanted:
            return

        def _key(p):
            return (p.place_query, None if p.place_has_country else country)

        try:
            found = await get_geocoder(self.hass).async_lookup_many(
                [_key(p) for p in wanted]
            )
        except Exception:  # noqa: BLE001 - never let a map pin break the update
            _LOGGER.exception("Approximate location lookup failed")
            return
        for parcel in wanted:
            coord = found.get(_key(parcel))
            if coord:
                parcel.latitude, parcel.longitude = coord
                parcel.location_name = parcel.place_query
                parcel.location_approximate = True

    def _persist_cookies(self) -> None:
        cookie = self.client.export_cookies()
        if cookie and cookie != self.config_entry.data.get(CONF_COOKIE):
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_COOKIE: cookie},
            )
