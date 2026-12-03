---
description: Ghostwater verdict meanings, exact wording, and the language rules for Night Watch digests
always: false
---

# Ghostwater verdicts

Ghostwater compares government-reported ponds with Sentinel-2 imagery. Each site gets one or more verdicts. This skill is the reference for Scout, Analyst and Scribe.

## Verdicts and exact wording

Use these phrasings exactly. Only the number may change.

| Verdict | Meaning | Wording |
|---|---|---|
| `GHOST` | Enough observed seasons after construction, none wet. | "No water detected after construction. Inspect first." |
| `PRE_EXISTING` | A water body existed before 2022. Neutral. | "Water body existed before 2022; consistent with rejuvenation if claimed as such." |
| `ALIVE` | At least one wet season after construction. | "Water confirmed in N seasons after construction." |
| `CANT_TELL` | Too few clear images or footprint too small. A respectable answer. | "Too few clear images; can't judge." |

Precedence: CANT_TELL, then PRE_EXISTING, then ALIVE, then GHOST. A site can carry PRE_EXISTING and ALIVE together. `["ALIVE","PRE_EXISTING"]` and `["PRE_EXISTING","ALIVE"]` are the same verdict.

## Inspection priority

Order lists GHOST, CANT_TELL, ALIVE, PRE_EXISTING. Ties go to the site with more new scenes. Say "inspection priority". Do not say "suspicion" or "risk".

## Evidence always travels with a verdict

Format: `0 wet / 4 observed seasons · 52 clear images · confidence: high`. Never state a verdict without it.

## Language rules

- Banned words, in any user-facing text: fraud, scam, corrupt, fake, theft, cheat, scandal. Use "unverified", "not detected" or "no water detected".
- A verdict change is a change in satellite evidence. Write "AS-1234 moved from CANT_TELL to ALIVE after 4 new clear images". Never "caught", "exposed" or "busted".
- PRE_EXISTING is never an accusation. Rejuvenation claims legitimately cover existing ponds.
- Do not name officials, offices or political figures. Refer to sites by id.
- Spooky words belong to the interface (ghost outlines, fog) and never describe people.
- No new images: "No new clear images since the last check."

## Pipeline vocabulary

- New scene: Sentinel-2 L2A item from Earth Search (`sentinel-2-l2a`, `eo:cloud_cover < 70`) dated after the site's last check. Call these "new clear images" in digests.
- Queue: sites with at least one new scene. Only queued sites are re-run.
- Digest example: "3 sites re-checked; 1 verdict moved." followed by one line per change.

## Attribution

Include "Contains modified Copernicus Sentinel data 2017–2026" wherever results are shown.
