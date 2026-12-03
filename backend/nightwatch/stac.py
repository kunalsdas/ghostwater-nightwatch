"""Earth Search STAC helpers. Body/parse/count are pure; fetch uses urllib."""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Optional

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
MAX_CLOUD = 70
HALF_DEG = 0.0005  # ~50 m: a small box around the pond


def parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def search_body(lat: float, lon: float, since: datetime, limit: int = 50) -> dict[str, Any]:
    return {
        "collections": [COLLECTION],
        "bbox": [lon - HALF_DEG, lat - HALF_DEG, lon + HALF_DEG, lat + HALF_DEG],
        "datetime": f"{iso(since)}/..",
        "query": {"eo:cloud_cover": {"lt": MAX_CLOUD}},
        "limit": limit,
        "fields": {"include": ["id", "properties.datetime", "properties.eo:cloud_cover"]},
    }


def parse_items(response: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    for f in response.get("features", []) or []:
        props = f.get("properties", {}) or {}
        if props.get("datetime"):
            out.append(
                {
                    "id": f.get("id"),
                    "datetime": props["datetime"],
                    "cloud_cover": props.get("eo:cloud_cover"),
                }
            )
    return out


def count_new(items: Iterable[Mapping[str, Any]], since: datetime) -> int:
    """Scenes strictly after `since` with cloud cover below the limit (unique ids)."""
    seen = set()
    for it in items:
        cc = it.get("cloud_cover")
        if cc is not None and cc >= MAX_CLOUD:
            continue
        try:
            when = parse_dt(it["datetime"])
        except (KeyError, ValueError):
            continue
        if when > since:
            seen.add(it.get("id") or it["datetime"])
    return len(seen)


def search(body: Mapping[str, Any], timeout: float = 20.0) -> dict[str, Any]:
    req = urllib.request.Request(
        f"{STAC_URL}/search",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/geo+json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https URL
        return json.loads(resp.read().decode())


def fetch_new_scenes(site: Mapping[str, Any], since: datetime) -> int:
    """One small STAC search for this site; returns the count of new scenes."""
    body = search_body(float(site["lat"]), float(site["lon"]), since)
    return count_new(parse_items(search(body)), since)


def count_from_mcp(payload: Any, since: datetime) -> Optional[int]:
    """Count new scenes from a `search_scenes` response; None for an error or odd shape."""
    if not isinstance(payload, Mapping) or "error" in payload:
        return None
    data = payload.get("data", payload)
    scenes = data.get("scenes") if isinstance(data, Mapping) else None
    if not isinstance(scenes, list):
        return None
    items = [{"id": sc.get("item_id"), "datetime": sc.get("date") or "", "cloud_cover": sc.get("cloud_cover")}
             for sc in scenes if isinstance(sc, Mapping)]
    return count_new(items, since)


def verdicts_from_mcp(payload: Any) -> Optional[list[str]]:
    """Verdict list from a `site_verdict` response; None for an error or odd shape."""
    if not isinstance(payload, Mapping) or "error" in payload:
        return None
    data = payload.get("data", payload)
    v = data.get("verdicts") if isinstance(data, Mapping) else None
    return [str(x) for x in v] if isinstance(v, list) else None
