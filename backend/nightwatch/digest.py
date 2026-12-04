"""Scribe: plain-language digest wording. Pure."""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from .report import build_groups, is_changed, render_text
from .verdicts import ATTRIBUTION, evidence_line, label, plural, scrub, verdict_sentence

NO_NEWS = "No new clear images since the last check."


def _num(v: Any) -> Optional[int]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(round(v))


def extra_lines(r: Mapping[str, Any]) -> list[str]:
    """Neutral lines for the new site fields (outline offset, source offset, inspection)."""
    out: list[str] = []
    nw = r.get("new_water_nearby")
    if isinstance(nw, Mapping):
        n = _num(nw.get("centroid_offset_m"))
        if n is not None:
            out.append(f"{r['id']}: outline re-anchored to water that appeared after construction "
                       f"({n} m from the reported point).")
    la = r.get("location_agreement")
    if isinstance(la, Mapping):
        n = _num(la.get("pdf_vs_portal_m"))
        if n is not None:
            out.append(f"{r['id']}: location sources differ by {n} m.")
    if r.get("inspection_conducted") == "Yes":
        out.append(f"{r['id']}: inspection already conducted.")
    return [scrub(x) for x in out]


def _change_line(r: Mapping[str, Any]) -> str:
    n = int(r.get("new_scenes") or 0)
    text = (
        f"{r['id']} moved from {label(r['from'])} to {label(r['to'])} "
        f"after {plural(n, 'new clear image')}. "
        f"{verdict_sentence(r['to'], r.get('evidence'), r.get('location_note'))} "
        f"{evidence_line(r.get('evidence'), r.get('confidence'))}"
    )
    return scrub(text)


def build_digest(
    results: Sequence[Mapping[str, Any]], run_id: str, created_at: str, scanned: int = 0
) -> dict[str, Any]:
    """Build a digest from Analyst results (status "ok" or "failed")."""
    ok = [r for r in results if r.get("status") == "ok"]
    failed = [r for r in results if r.get("status") != "ok"]
    changed = [r for r in ok if r.get("from") != r.get("to")]
    same = [r for r in ok if r.get("from") == r.get("to")]
    groups = build_groups(ok, _change_line, extra_lines)

    if not results:
        headline = NO_NEWS
        notes: list[str] = []
        if scanned:
            notes.append(f"{plural(scanned, 'site')} checked for new imagery.")
    else:
        moved = (
            f"{plural(len(changed), 'verdict')} moved"
            if len(changed) != 1
            else "1 verdict moved"
        )
        headline = f"{plural(len(ok), 'site')} re-checked; {moved}." if ok else (
            f"{plural(len(failed), 'site')} could not be re-checked."
        )
        notes = []
        unchanged = [r for r in same if not is_changed(r)]
        if unchanged:
            ids = ", ".join(r["id"] for r in unchanged)
            notes.append(f"Unchanged after new images: {ids}.")
            for r in unchanged:
                notes.extend(extra_lines(r))
        if failed and ok:
            ids = ", ".join(r["id"] for r in failed)
            notes.append(f"Could not be re-checked, will retry next run: {ids}.")
        elif failed:
            ids = ", ".join(r["id"] for r in failed)
            notes.append(f"Will retry next run: {ids}.")
    item_lines = [i["text"] for g in groups for i in g["items"] + ([{"text": g["more"]}] if g["more"] else [])]
    lines = item_lines + notes
    headline = scrub(headline)
    lines = [scrub(x) for x in lines]
    notes = [scrub(x) for x in notes]
    return {
        "run_id": run_id,
        "created_at": created_at,
        "headline": headline,
        "lines": lines,
        "groups": groups,
        "notes": notes,
        "text": "\n".join([headline, *render_text(groups), *notes]),
        "attribution": ATTRIBUTION,
    }
