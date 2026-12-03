# GHOSTWATER NIGHT WATCH — Voice and ethics

Copied from the main Ghostwater repo and extended for digests. The verdict wording below is authoritative and must match the main repo.

## Banned words
Never use these in any user-facing text (UI copy, verdicts, generated text, error messages): **fraud, scam, corrupt, fake, theft, cheat, scandal**. If one appears, replace with neutral wording (e.g. "not detected", "unverified", "no water detected").

## Exact verdict wording
- **GHOST:** "No water detected after construction. Inspect first."
- **PRE_EXISTING:** "Water body existed before 2022; consistent with rejuvenation if claimed as such."
- **ALIVE:** "Water confirmed in N seasons after construction."
- **CANT_TELL:** "Too few clear images; can't judge."

Never deviate from these base phrasings; only fill in the numbers.

## Evidence always shown
Every verdict display carries the **evidence counts and the confidence level** next to it, e.g. "0 wet / 4 observed seasons · 52 clear images · confidence: high". Never show a verdict without its evidence.

## PRE_EXISTING is neutral
Amrit Sarovar explicitly covers rejuvenation of existing ponds. Water before 2022 is not wrongdoing when the claim was a rejuvenation. Always label PRE_EXISTING neutrally and note "consistent with rejuvenation" where the claim type says so. Never frame it as an accusation.

## Tone
Spookiness lives in the **interface only** (ghost outlines, flicker, fog, night globe, "The spirits are hiding behind clouds. Try a drier month."). It is **never aimed at people or officials** — no haunted language about claimants, departments, or governments. We prioritise inspections; we do not accuse.

## General
- Frame everything as inspection prioritisation, not investigation of wrongdoing.
- Don't name officials, offices, or political figures in copy.
- Honest uncertainty is a feature: CANT_TELL is a valid, respectable answer.
- Show imagery and counts so users can check our work themselves.

## Night Watch additions
- Digests, queue notes, run logs and API error messages are user-facing text. The banned-word list applies to all of them, including text that comes from site names in source data. The backend replaces banned words before anything is stored or shown.
- A verdict change is a change in the satellite evidence, not a statement about anyone. Write "moved from CANT_TELL to ALIVE after 4 new clear images", never "caught" or "exposed".
- Order lists by inspection priority (GHOST, then CANT_TELL, then ALIVE, then PRE_EXISTING), and say "inspection priority", not "suspicion" or "risk".
- A run that finds no new images says so plainly: "No new clear images since the last check."
