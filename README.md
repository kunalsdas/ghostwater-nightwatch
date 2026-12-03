# Ghostwater Night Watch

A [Kiro Crew](https://kiro.dev) app that keeps watching every pond [Ghostwater](https://github.com/OWNER/ghostwater) has checked. Ghostwater compares government-reported Amrit Sarovar ponds with Sentinel-2 imagery. Night Watch re-checks a site whenever new satellite images arrive and says which verdicts moved. Everything is framed as inspection priority.

> Placeholder link: replace `https://github.com/OWNER/ghostwater` with the real Ghostwater repository URL.

## What it does

1. **Scout** finds sites with new Sentinel-2 scenes since their last check. It makes one small search per site against Earth Search STAC (`https://earth-search.aws.element84.com/v1`, collection `sentinel-2-l2a`, `eo:cloud_cover < 70`) and writes a queue.
2. **Analyst** re-runs the Ghostwater engine for queued sites only and diffs each new verdict against the previous one.
3. **Scribe** writes a short digest, for example: "3 sites re-checked; AS-xxxx moved from CANT_TELL to ALIVE after 4 new clear images", using the exact verdict wording from `.kiro/steering/voice-and-ethics.md`.

Verdicts: `ALIVE`, `PRE_EXISTING`, `GHOST`, `CANT_TELL`. The watchlist is ordered GHOST, CANT_TELL, ALIVE, PRE_EXISTING, with ties going to the site with more new scenes.

## How it uses Kiro Crew

| Feature | Where |
|---|---|
| Agents | `agents/scout.json`, `agents/analyst.json`, `agents/scribe.json` |
| Skill | `skills/ghostwater-verdicts/SKILL.md` (verdict meanings and language rules) |
| Cron | `app.json`: weekly, `every: 604800`, asks the crew to run the night watch |
| Backend | `backend/server.py` (standard library only), logic in `backend/nightwatch/` |
| UI | `ui/`: dark Night Watch page with watchlist, run button, latest digest and verdict-change timeline |
| Kiro specs and steering | `.kiro/steering/`, `.kiro/specs/night-watch/` |

### Backend API

All under `/api/apps/ghostwater-nightwatch`, plus `/health`.

- `GET /sites`: watchlist with `last_checked`, `last_verdict`, `new_scenes`, plus recent verdict changes
- `GET /digests`: digests, newest first
- `POST /check` with `{"max_sites": 5}`: starts Scout, Analyst, Scribe for up to N sites and returns `{"run_id": ...}`
- `GET /runs/<id>`: run status, queue, results and digest

The agents run the same stages from the command line: `python3 backend/cli.py scout|analyst|scribe`.

### Configuration

| Variable | Default |
|---|---|
| `GHOSTWATER_ROOT` | `../ghostwater` next to this repo |
| `GHOSTWATER_CLAIMS` | `$GHOSTWATER_ROOT/data/claims/assam_all.json` |
| `GHOSTWATER_DATA` | `$GHOSTWATER_ROOT/data` if it has `sites/`, else `$GHOSTWATER_ROOT/web/public/data` |

State is stored in `state.json` in the app data directory (`KIROCREW_APP_DATA_DIR`, default `~/.kiro/crew/apps/ghostwater-nightwatch/data`). The engine needs `uv` and the Ghostwater engine dependencies. No secrets are needed.

## Install

```bash
cd ui && npm install && npm run build && cd ..
kirocrew app install .
kirocrew app enable ghostwater-nightwatch
kirocrew app info ghostwater-nightwatch
```

To point at another Ghostwater checkout, set `GHOSTWATER_ROOT` in the environment that starts Kiro Crew.

## Tests

```bash
cd backend && uv run --with pytest --with hypothesis python -m pytest
```

Unit tests cover wording, queue building, digests, STAC parsing and the pipeline with fakes. Hypothesis properties check that the verdict diff is symmetric and idempotent and that digests never contain banned words.

## Screenshots

_Placeholder: add `docs/night-watch.png` once the page has been captured._

## Attribution

Contains modified Copernicus Sentinel data 2017–2026

Verdicts describe satellite evidence only. They are a way to choose where to inspect first, not a statement about any person or office.
