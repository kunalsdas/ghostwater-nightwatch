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

Site results are read from `<data>/sites/<id>.json`, so the order is `GHOSTWATER_DATA/sites`, then `../ghostwater/data/sites`, then `../ghostwater/web/public/data/sites`. The watchlist also carries `inspection_conducted`, `location_agreement`, `success_story`, `new_water_nearby` and `footprint_source_detail` (null when a file lacks them).

State is stored in `state.json` in the app data directory (`KIROCREW_APP_DATA_DIR`, default `~/.kiro/crew/apps/ghostwater-nightwatch/data`). The engine needs `uv` and the Ghostwater engine dependencies. No secrets are needed.

## Scene search through MCP (stac-mcp)

Scout and Analyst use the `stac-mcp` server from the Ghostwater repo (`mcp/stac-mcp`): Scout calls `search_scenes`, Analyst calls `site_verdict` before and after the engine run. Both agents declare it under `mcpServers` in `agents/*.json`.

- **Fallback.** If MCP is unavailable or a call returns an error, the backend searches Earth Search directly (Scout) or reads the site result file (Analyst). Each run records which path supplied scene counts (`path`: `mcp` or `direct`). Counts from different paths are never compared; the first count from a new path becomes the baseline.
- **No absolute paths in the repo.** `agents/*.json` contain the placeholder `{{GHOSTWATER_ROOT}}`. It stands for your Ghostwater checkout (env `GHOSTWATER_ROOT`, default `../ghostwater`).
- **If Kiro Crew does not expand the placeholder**, run `GHOSTWATER_ROOT=/path/to/ghostwater scripts/configure-mcp.sh`. It writes `agents/.local/scout.json` and `agents/.local/analyst.json` with absolute paths (gitignored). Whether Crew expands the placeholder itself has not been verified by a live run.
- `stac-mcp` needs Python 3.12 and `uv sync` in `mcp/stac-mcp`; without it the direct fallback is used.
- Check the agent files with `kirocrew agent validate agents`.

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
cd backend && uv run --python 3.12 --with pytest --with hypothesis python -m pytest
```

Unit tests cover wording, queue building, digests, STAC parsing and the pipeline with fakes. Hypothesis properties check that the verdict diff is symmetric and idempotent and that digests never contain banned words.

## Standalone preview (no Crew host)

The page can't be enabled until you trust the app in the Crew App Store. To see it in a normal browser, for example to take screenshots:

```bash
cd ui && npm install && npm run preview:standalone
```

This builds the UI with a mocked host SDK, starts the real backend (`backend/server.py`, using `GHOSTWATER_ROOT` as usual) and serves both at **http://127.0.0.1:5288/**. The port is fixed. If 5288 (or the internal backend port 5289) is taken, the command exits with a message naming the port. Stop it with Ctrl+C. The preview uses the normal app state directory; set `KIROCREW_APP_DATA_DIR` to a temp folder to keep it separate.

## Screenshots

_Placeholder: add `docs/night-watch.png` once the page has been captured._

## Attribution

Contains modified Copernicus Sentinel data 2017–2026

Verdicts describe satellite evidence only. They are a way to choose where to inspect first, not a statement about any person or office.
