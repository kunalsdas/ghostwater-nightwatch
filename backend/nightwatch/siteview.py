"""Tolerant view of the optional site fields written by the Ghostwater engine. Pure.

Any field may be missing or of an unexpected type; it then reads as None. Text is scrubbed.
Image paths are never built here: `thumb` is passed on exactly as the engine wrote it.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

from .verdicts import scrub

KINDS = ("claim", "lost_water", "control")
EVIDENCE_KEYS = ("observed_seasons_after", "wet_seasons_after", "wet_seasons_before",
                 "valid_obs_count", "sar_filled_seasons")


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return None
    return float(v)


def _str(v: Any) -> Optional[str]:
    return scrub(v.strip()) if isinstance(v, str) and v.strip() else None


def clean_evidence(ev: Any) -> dict[str, int]:
    ev = ev if isinstance(ev, Mapping) else {}
    return {k: int(n) for k in EVIDENCE_KEYS if (n := _num(ev.get(k))) is not None}


def clean_new_water(v: Any) -> Optional[dict[str, Any]]:
    if not isinstance(v, Mapping):
        return None
    out = {"area_m2": _num(v.get("area_m2")), "centroid_offset_m": _num(v.get("centroid_offset_m")),
           "first_seen": _str(v.get("first_seen"))}
    return out if any(x is not None for x in out.values()) else None


def clean_location_agreement(v: Any) -> Optional[dict[str, Any]]:
    if not isinstance(v, Mapping):
        return None
    used = v.get("used")
    return {"pdf_vs_portal_m": _num(v.get("pdf_vs_portal_m")), "used": used if used in ("portal", "pdf") else None}


def clean_extras(site: Mapping[str, Any]) -> dict[str, Any]:
    """The optional fields as the API returns them."""
    insp = site.get("inspection_conducted")
    kind = site.get("kind")
    return {
        "kind": kind if kind in KINDS else None,
        "state": _str(site.get("state")),
        "inspection_conducted": insp if insp in ("Yes", "No") else None,
        "location_note": _str(site.get("location_note")),
        "location_agreement": clean_location_agreement(site.get("location_agreement")),
        "success_story": site.get("success_story") if isinstance(site.get("success_story"), bool) else None,
        "new_water_nearby": clean_new_water(site.get("new_water_nearby")),
        "footprint_source_detail": _str(site.get("footprint_source_detail")),
        "evidence": clean_evidence(site.get("evidence")),
    }
