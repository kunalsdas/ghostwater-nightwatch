"""Queue building for the Scout. Pure."""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from .verdicts import normalize, priority_key


def build_queue(
    sites: Iterable[Mapping[str, Any]],
    new_scenes: Mapping[str, int],
    max_sites: int,
) -> list[dict[str, Any]]:
    """Sites with at least one new scene, highest inspection priority first, capped."""
    items = []
    for s in sites:
        n = int(new_scenes.get(s["id"], 0) or 0)
        if n > 0:
            items.append(
                {"id": s["id"], "new_scenes": n, "verdict": list(normalize(s.get("verdict")))}
            )
    items.sort(key=priority_key)
    return items[: max(0, int(max_sites))]
