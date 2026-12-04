"""Verdict wording, banned-word scrubbing, diffing and inspection priority.

Pure functions only. Wording comes from .kiro/steering/voice-and-ethics.md.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping, Optional, Sequence

ATTRIBUTION = "Contains modified Copernicus Sentinel data 2017–2026"

# Precedence used by Ghostwater: CANT_TELL -> PRE_EXISTING -> ALIVE -> GHOST.
PRECEDENCE = ("CANT_TELL", "PRE_EXISTING", "ALIVE", "GHOST")

# Lower rank = inspect sooner.
PRIORITY_RANK = {"GHOST": 0, "CANT_TELL": 1, "ALIVE": 2, "PRE_EXISTING": 3}
NO_VERDICT_RANK = 4

BANNED_WORDS = ("fraud", "scam", "corrupt", "fake", "theft", "cheat", "scandal")
REPLACEMENT = "unverified"
_BANNED_RE = re.compile("|".join(BANNED_WORDS), re.IGNORECASE)


def scrub(text: str) -> str:
    """Replace banned words (as substrings, any case) with neutral wording."""
    out = str(text)
    while True:
        new = _BANNED_RE.sub(REPLACEMENT, out)
        if new == out:
            return out
        out = new


def contains_banned(text: str) -> bool:
    return _BANNED_RE.search(text) is not None


def normalize(verdict: Optional[Iterable[str]]) -> tuple[str, ...]:
    """Order-independent verdict identity: unique values in precedence order."""
    if not verdict:
        return ()
    if isinstance(verdict, str):
        verdict = [verdict]
    seen = {str(v).strip().upper() for v in verdict if str(v).strip()}
    known = [v for v in PRECEDENCE if v in seen]
    unknown = sorted(seen - set(PRECEDENCE))
    return tuple(known + unknown)


def label(verdict: Optional[Iterable[str]]) -> str:
    v = normalize(verdict)
    return " + ".join(v) if v else "NONE"


def diff_verdicts(
    old: Optional[Iterable[str]], new: Optional[Iterable[str]]
) -> Optional[dict[str, list[str]]]:
    """Return {"from": [...], "to": [...]} when the verdict set differs, else None."""
    a, b = normalize(old), normalize(new)
    if a == b:
        return None
    return {"from": list(a), "to": list(b)}


def priority_rank(verdict: Optional[Iterable[str]]) -> int:
    v = normalize(verdict)
    if not v:
        return NO_VERDICT_RANK
    return min(PRIORITY_RANK.get(x, NO_VERDICT_RANK) for x in v)


def _display_category(verdict: Any, note: Any) -> str:
    from .category import display_category  # local import: category imports this module
    return display_category(verdict, note)


def priority_key(site: Mapping[str, Any]) -> tuple[int, int, str]:
    """Sort key: inspection priority, then more new scenes first, then id.

    Sites whose coordinates need checking sort after true no-water sites and before can't-tell.
    """
    rank = priority_rank(site.get("verdict")) * 2
    if rank == 0 and _display_category(site.get("verdict"), site.get("location_note")) == "check_coordinates":
        rank = 1
    return (
        rank,
        -int(site.get("new_scenes") or 0),
        str(site.get("id", "")),
    )


def _count(evidence: Mapping[str, Any], key: str) -> int:
    try:
        return int(evidence.get(key, 0) or 0)
    except (TypeError, ValueError):
        return 0


def verdict_sentence(
    verdict: Optional[Iterable[str]], evidence: Optional[Mapping[str, Any]], location_note: Any = None
) -> str:
    """Exact verdict wording from voice-and-ethics.md; only the numbers are filled in.

    A no-water site with a location note reads as "coordinates need checking" instead.
    """
    ev = evidence or {}
    from .category import CHECK_COORDINATES, CHECK_COORDINATES_SENTENCE, display_category
    if display_category(verdict, location_note) == CHECK_COORDINATES:
        return CHECK_COORDINATES_SENTENCE
    parts = []
    for v in normalize(verdict):
        if v == "GHOST":
            parts.append("No water detected after construction. Inspect first.")
        elif v == "PRE_EXISTING":
            parts.append(
                "Water body existed before 2022; consistent with rejuvenation if claimed as such."
            )
        elif v == "ALIVE":
            parts.append(
                f"Water confirmed in {_count(ev, 'wet_seasons_after')} seasons after construction."
            )
        elif v == "CANT_TELL":
            parts.append("Too few clear images; can't judge.")
    return scrub(" ".join(parts))


def evidence_line(evidence: Optional[Mapping[str, Any]], confidence: Optional[str]) -> str:
    """e.g. "0 wet / 4 observed seasons · 52 clear images · confidence: high"."""
    ev = evidence or {}
    return scrub(
        f"{_count(ev, 'wet_seasons_after')} wet / {_count(ev, 'observed_seasons_after')} "
        f"observed seasons · {_count(ev, 'valid_obs_count')} clear images · "
        f"confidence: {confidence or 'low'}"
    )


def plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"
