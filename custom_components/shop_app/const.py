"""Constants for the Shop integration."""

from __future__ import annotations

DOMAIN = "shop_app"

BASE_URL = "https://shop.com"
ORDERS_URL = f"{BASE_URL}/web/api/orders"
USER_URL = f"{BASE_URL}/web/api/user"
DELIVERY_DATA_URL = BASE_URL + "/deliveries/{delivery_id}.data"
# Used by shop.com's "Add order manually" form.
DELIVERY_ADD_URL = f"{BASE_URL}/web/api/delivery/add"
CARRIERS_URL = f"{BASE_URL}/web/api/delivery/carriers"

CONF_COOKIE = "cookie"
CONF_USER_AGENT = "user_agent"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_APPROXIMATE_LOCATIONS = "approximate_locations"

DEFAULT_SCAN_INTERVAL = 30  # minutes
MIN_SCAN_INTERVAL = 10  # minutes
MAX_SCAN_INTERVAL = 1440  # minutes (once a day)
DEFAULT_APPROXIMATE_LOCATIONS = True
# Manual refreshes closer together than this are merged (seconds).
MANUAL_REFRESH_COOLDOWN = 30

SERVICE_REFRESH = "refresh"
SERVICE_ADD_PARCEL = "add_parcel"
ATTR_TRACKING_NUMBER = "tracking_number"
ATTR_CARRIER = "carrier"
ATTR_NAME = "name"
# Shop's carrier list (~1,300 entries) changes rarely; refetch at most this often.
CARRIERS_CACHE_SECONDS = 24 * 3600

# Shop sessions come from a real browser login, so present as a browser.
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# How many pages of the "all" list to read for recent deliveries (5 + 10/page).
RECENT_PAGES = 2
# Upper bound on active-list pages, in case of a very busy account.
MAX_ACTIVE_PAGES = 5
# Detail (tracking number, events) is fetched for at most this many active parcels.
MAX_DETAIL_FETCHES = 10
# Tracking events kept per parcel (newest first).
MAX_EVENTS = 15

# The parcels card, served by the integration itself.
CARD_FILENAME = "shop-parcels-card.js"
CARD_URL_PATH = f"/{DOMAIN}_static/{CARD_FILENAME}"
CARD_VERSION = "0.4.0"

# Progress step kinds seen on shop.com.
STEP_PREPARING = "PREPARING"
STEP_LABEL_CREATED = "LABEL_CREATED"
STEP_IN_TRANSIT = "IN_TRANSIT"
STEP_OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
STEP_COMPLETE = "COMPLETE"
# Live deliveries use this step kind. It is not one of the five progress steps.
STEP_READY_FOR_PICKUP = "READY_FOR_PICKUP"

# Carrier label when Shop has no courier. The aggregator dedupes on it.
SHOP_CARRIER = "Shop"
# How long a delivered parcel stays on the contract delivered sensor.
# Fixed for now; 7 days matches the parcel-suite default.
DELIVERED_RETENTION_DAYS = 7
CONTENTS_MAX_LEN = 120

# Rough map pins from place names in tracking text (OpenStreetMap Nominatim).
GEOCODE_URL = "https://nominatim.openstreetmap.org/search"
GEOCODE_USER_AGENT = (
    "HomeAssistant-Shop-integration "
    "(+https://github.com/andrewstech/Ha-Shop-integration)"
)
# New places looked up per refresh (Nominatim allows one request a second).
GEOCODE_MAX_PER_REFRESH = 5
# Places remembered between restarts.
GEOCODE_CACHE_SIZE = 500