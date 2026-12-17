"""Pull a rough place name out of carrier tracking text.

Kept free of Home Assistant imports so it can be tested on its own.

Carriers often say where a parcel is only in words: an event's location field
("Coalville, England, GB") or the message itself ("Parcel arrived at
disruption centre hinkley", "Out for delivery Coalville"). These helpers turn
that text into a short query for a geocoder. The result is only a guess, so
pins built from it are marked as approximate.
"""

from __future__ import annotations

import re
from typing import Any

# Words that name a carrier site; the place usually comes right after them.
_SITE = (
    r"(?:depot|hub|centre|center|facility|warehouse|office|station|terminal|"
    r"sort(?:ing)?\s+(?:centre|center|office|facility)|delivery\s+office|"
    r"post\s+office|service\s+point|parcel\s?shop|pick[\s-]?up\s+point)"
)
# A place: up to four words of letters (with - ' .), no digits.
_PLACE = r"(?P<place>[A-Za-z][A-Za-z.'\-]*(?:\s+[A-Za-z][A-Za-z.'\-]*){0,3})"

_PATTERNS = [
    # "... at disruption centre hinkley", "... at our depot in Hinckley"
    re.compile(rf"\b{_SITE}\s*(?:in|at|near|-|:|,)?\s+{_PLACE}", re.I),
    # "Out for delivery Coalville", "out for delivery in Coalville"
    re.compile(rf"\bout\s+for\s+delivery\s+(?:in|from|to|at)?\s*{_PLACE}", re.I),
    # "Arrived in Leicester", "Departed from East Midlands"
    re.compile(
        rf"\b(?:arrived|departed|received|processed|scanned|sorted|held|"
        rf"collected|dispatched)\s+(?:at|in|from|into)\s+(?:the\s+)?{_PLACE}",
        re.I,
    ),
]

# Words that end a place name ("Coalville today", "Hinckley and will…").
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "between", "by", "due", "for", "from",
    "has", "have", "in", "is", "it", "next", "of", "on", "or", "our", "should",
    "that", "the", "this", "to", "today", "tomorrow", "tonight", "was", "we",
    "were", "will", "with", "within", "your", "you", "soon", "shortly", "now",
    "morning", "afternoon", "evening", "am", "pm", "parcel", "package",
    "delivery", "depot", "hub", "centre", "center", "facility", "warehouse",
    "office", "driver", "courier", "local", "nearest", "network", "address",
    "customs", "carrier", "sender", "recipient",
}
# Whole answers that are never a place.
_NOT_PLACES = {"gb", "uk", "united kingdom", "england", "us", "usa", "unknown", "n/a"}


def _clean(place: str) -> str | None:
    words: list[str] = []
    for word in place.split():
        if word.lower().strip(".'-") in _STOP_WORDS:
            break
        words.append(word.strip(".'-"))
    text = " ".join(w for w in words if w)
    if len(text) < 3 or text.lower() in _NOT_PLACES:
        return None
    return text


def place_from_message(message: Any) -> str | None:
    """Return a place name mentioned in a tracking message, if any."""
    if not isinstance(message, str) or not message:
        return None
    for pattern in _PATTERNS:
        for match in pattern.finditer(message):
            place = _clean(match.group("place"))
            if place:
                return place
    return None


def place_from_location_text(text: Any) -> str | None:
    """Tidy a carrier's location text ("COALVILLE, England, GB")."""
    if not isinstance(text, str):
        return None
    text = " ".join(text.split()).strip(" ,")
    if len(text) < 3 or text.lower() in _NOT_PLACES:
        return None
    if re.search(r"[A-Za-z]{3,}", text) is None:
        return None
    return text


def place_hint(events: list[dict[str, Any]]) -> tuple[str, bool] | None:
    """The newest place named in a parcel's events (newest first).

    Returns ``(query, has_country)``: ``has_country`` is True when the text
    already names a country, so the geocoder shouldn't restrict it to the home
    country.
    """
    for event in events:
        loc = place_from_location_text(event.get("location"))
        if loc:
            return loc, "," in loc
        msg = place_from_message(event.get("message"))
        if msg:
            return msg, False
    return None
