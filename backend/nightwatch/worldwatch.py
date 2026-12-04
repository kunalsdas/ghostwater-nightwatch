"""Read-only view of <data>/lost-waters/index.json (World Watch). Tolerant and pure apart from the read."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from .verdicts import scrub

VERDICT_LABEL = {
    "GONE": "Water gone",
    "SHRINKING": "Water shrinking",
    "STILL_HERE": "Water still here",
    "RETURNED": "Water returned",
    "APPEARED": "Water appeared",
}


def _km2(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) == float("inf"):
        return None
    return round(float(v), 2)


def _row(item: Any) -> Optional[dict[str, Any]]:
    if not isinstance(item, dict) or not isinstance(item.get("id"), str):
        return None
    areas = item.get("yearly_water_area_km2")
    years: list[tuple[int, float]] = []
    if isinstance(areas, dict):
        for k, v in areas.items():
            try:
                y, a = int(k), _km2(v)
            except (TypeError, ValueError):
                continue
            if a is not None:
                years.append((y, a))
    years.sort()
    raw = item.get("lost_water_verdict")
    code = raw.strip().upper() if isinstance(raw, str) else ""
    country = item.get("country")
    return {
        "id": scrub(item["id"]),
        "name": scrub(str(item.get("name") or item["id"])),
        "country": scrub(country) if isinstance(country, str) else None,
        "verdict": code or None,
        "verdict_label": scrub(VERDICT_LABEL.get(code, code.replace("_", " ").capitalize())) if code else None,
        "first_year": years[0][0] if years else None,
        "last_year": years[-1][0] if years else None,
        "first_km2": years[0][1] if years else None,
        "last_km2": years[-1][1] if years else None,
    }


def read_world_watch(data: Path) -> list[dict[str, Any]]:
    try:
        raw = json.loads((data / "lost-waters" / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    return [r for r in map(_row, raw) if r]
