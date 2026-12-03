"""Scribe: plain-language digest wording. Pure."""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .verdicts import ATTRIBUTION, evidence_line, label, plural, scrub, verdict_sentence

NO_NEWS = "No new clear images since the last check."


def _change_line(r: Mapping[str, Any]) -> str:
    n = int(r.get("new_scenes") or 0)
    text = (
        f"{r['id']} moved from {label(r['from'])} to {label(r['to'])} "
        f"after {plural(n, 'new clear image')}. "
        f"{verdict_sentence(r['to'], r.get('evidence'))} "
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

    if not results:
        headline = NO_NEWS
        lines: list[str] = []
        if scanned:
            lines.append(f"{plural(scanned, 'site')} checked for new imagery.")
    else:
        moved = (
            f"{plural(len(changed), 'verdict')} moved"
            if len(changed) != 1
            else "1 verdict moved"
        )
        headline = f"{plural(len(ok), 'site')} re-checked; {moved}." if ok else (
            f"{plural(len(failed), 'site')} could not be re-checked."
        )
        lines = [_change_line(r) for r in changed]
        if same:
            ids = ", ".join(r["id"] for r in same)
            lines.append(f"Unchanged after new images: {ids}.")
        if failed and ok:
            ids = ", ".join(r["id"] for r in failed)
            lines.append(f"Could not be re-checked, will retry next run: {ids}.")
        elif failed:
            ids = ", ".join(r["id"] for r in failed)
            lines.append(f"Will retry next run: {ids}.")
    headline = scrub(headline)
    lines = [scrub(x) for x in lines]
    return {
        "run_id": run_id,
        "created_at": created_at,
        "headline": headline,
        "lines": lines,
        "text": "\n".join([headline, *lines]),
        "attribution": ATTRIBUTION,
    }
