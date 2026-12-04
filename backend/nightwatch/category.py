"""The one display category for a site. Pure.

Matches the main Ghostwater viewer: a GHOST verdict with a location note (the registered
point falls in a settlement, for example) is its own group and never reads "Inspect first".
Watchlist, night report groups, digest and queue order all read this.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

from .verdicts import normalize, scrub

NO_WATER = "no_water"
CHECK_COORDINATES = "check_coordinates"
CANT_TELL = "cant_tell"
WATER_CONFIRMED = "water_confirmed"
WATER_BEFORE = "water_before"

# Display and sort order: true no-water sites, then coordinates to check, then the rest.
CATEGORY_ORDER = (NO_WATER, CHECK_COORDINATES, CANT_TELL, WATER_CONFIRMED, WATER_BEFORE)

CATEGORY_LABEL = {
    NO_WATER: "No water seen",
    CHECK_COORDINATES: "Coordinates need checking",
    CANT_TELL: "Can't tell",
    WATER_CONFIRMED: "Water confirmed",
    WATER_BEFORE: "Water before 2022",
}

CHECK_COORDINATES_SENTENCE = (
    "No water at the registered coordinates. The point falls in a settlement, "
    "so the coordinates may need checking before any visit."
)


def display_category(verdict: Optional[Iterable[str]], location_note: Any = None) -> str:
    """Headline verdict order ALIVE > GHOST > PRE_EXISTING > CANT_TELL. Total: never raises."""
    v = set(normalize(verdict))
    if "ALIVE" in v:
        return WATER_CONFIRMED
    if "GHOST" in v:
        has_note = isinstance(location_note, str) and location_note.strip() != ""
        return CHECK_COORDINATES if has_note else NO_WATER
    if "PRE_EXISTING" in v:
        return WATER_BEFORE
    return CANT_TELL


def category_rank(category: str) -> int:
    return CATEGORY_ORDER.index(category) if category in CATEGORY_ORDER else len(CATEGORY_ORDER)


def category_label(category: str) -> str:
    return scrub(CATEGORY_LABEL.get(category, category))
