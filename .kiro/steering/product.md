# GHOSTWATER NIGHT WATCH — Product

## What it is
A Kiro Crew app that keeps watching every pond in the Ghostwater watchlist. After each new Sentinel-2 satellite pass it finds the sites with fresh images, re-runs the Ghostwater engine for those sites only, and reports which verdicts moved.

## North star
Help decide where to inspect first, and keep that answer current. A site with new evidence should surface without anyone re-running the whole state.

## Pipeline
1. **Scout** asks the Earth Search STAC API for new scenes per site and writes a queue.
2. **Analyst** re-runs the engine for queued sites and diffs new verdicts against previous ones.
3. **Scribe** writes a short plain-language digest.

## Users
District officials, social-audit units, journalists, citizens. Same as Ghostwater.

## Non-goals
- No accusations. Verdict changes describe satellite evidence only.
- No new imagery processing. All verdicts come from the Ghostwater engine.
- No secrets, accounts or paid APIs. Earth Search is public.

## Framing
Inspection prioritisation, as in `voice-and-ethics.md`. The attribution "Contains modified Copernicus Sentinel data 2017–2026" appears on every screen that shows satellite-derived results.
