"""Night report grouping. Pure.

Groups the sites re-checked in one run. A site can appear in several groups.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .category import CHECK_COORDINATES, CHECK_COORDINATES_SENTENCE, NO_WATER, display_category
from .verdicts import evidence_line, normalize, plural, priority_key, scrub, verdict_sentence

CAP = 5  # items shown per group; the rest become a "+N more" line

CHANGED = "Changed since last watch"
INSPECT = "Inspect first"
COORDS = "Coordinates need checking"
COULD_NOT = "Could not judge"
NOT_INSPECTED = "Not yet inspected on the Mission register."


def confidence_changed(r: Mapping[str, Any]) -> bool:
    prev = r.get("from_confidence")
    return bool(prev) and prev != r.get("confidence")


def is_changed(r: Mapping[str, Any]) -> bool:
    return normalize(r.get("from")) != normalize(r.get("to")) or confidence_changed(r)


def _cat(r: Mapping[str, Any]) -> str:
    return display_category(r.get("to"), r.get("location_note"))


def _order(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(rows, key=lambda r: priority_key({"id": r.get("id", ""), "verdict": r.get("to"), "location_note": r.get("location_note"),
                                                    "new_scenes": r.get("new_scenes")}))


def _cap(title: str, key: str, rows: Sequence[Mapping[str, Any]], line, cap: int) -> dict[str, Any]:
    shown = rows[:cap]
    more = len(rows) - len(shown)
    return {"key": key, "title": title, "total": len(rows),
            "items": [{"id": r["id"], "text": scrub(line(r))} for r in shown],
            "more": f"+{more} more" if more > 0 else None}


def build_groups(
    ok_results: Sequence[Mapping[str, Any]], change_line, extras, cap: int = CAP
) -> list[dict[str, Any]]:
    """Non-empty groups in display order. `change_line(r)` and `extras(r)` come from the digest."""
    rows = _order(ok_results)
    ev = lambda r: evidence_line(r.get("evidence"), r.get("confidence"))  # noqa: E731

    def changed_line(r: Mapping[str, Any]) -> str:
        if normalize(r.get("from")) != normalize(r.get("to")):
            base = change_line(r)
        else:
            base = (f"{r['id']} confidence moved from {r.get('from_confidence')} to "
                    f"{r.get('confidence')}. {verdict_sentence(r.get('to'), r.get('evidence'), r.get('location_note'))} {ev(r)}")
        return " ".join([base, *extras(r)])

    def inspect_line(r: Mapping[str, Any]) -> str:
        return f"{r['id']}: {verdict_sentence(r.get('to'), r.get('evidence'), r.get('location_note'))} {ev(r)} {NOT_INSPECTED}"

    def coords_line(r: Mapping[str, Any]) -> str:
        return f"{r['id']}: {CHECK_COORDINATES_SENTENCE} {ev(r)}"

    def judge_line(r: Mapping[str, Any]) -> str:
        return f"{r['id']}: {verdict_sentence(r.get('to'), r.get('evidence'), r.get('location_note'))} {ev(r)}"

    specs = [
        (CHANGED, "changed", [r for r in rows if is_changed(r)], changed_line),
        (INSPECT, "inspect_first",
         [r for r in rows if "GHOST" in normalize(r.get("to")) and str(r.get("confidence")).lower() == "high"
          and _cat(r) == NO_WATER
          and r.get("inspection_conducted") == "No" and r.get("kind") != "control"], inspect_line),
        (COORDS, "coordinates", [r for r in rows if _cat(r) == CHECK_COORDINATES], coords_line),
        (COULD_NOT, "could_not_judge", [r for r in rows if "CANT_TELL" in normalize(r.get("to"))], judge_line),
    ]
    return [_cap(t, k, rs, fn, cap) for t, k, rs, fn in specs if rs]


def render_text(groups: Sequence[Mapping[str, Any]]) -> list[str]:
    """Plain-text lines for the groups: a heading with a count, then its items."""
    out: list[str] = []
    for g in groups:
        out.append(f"{g['title']} ({plural(g['total'], 'site')}):")
        out.extend(f"- {i['text']}" for i in g["items"])
        if g["more"]:
            out.append(f"- {g['more']}")
    return out
