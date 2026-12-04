# Ghostwater Night Watch

Night Watch is a [Kiro Crew](https://kiro.dev) app that keeps watching every pond in the Ghostwater watchlist. After each new Sentinel-2 pass it finds the sites with fresh clear images, re-runs the Ghostwater engine for those sites only, and reports which verdicts moved. Everything is framed as inspection priority: it says where to look first, and says nothing about people or offices.

## Connection to Ghostwater

Ghostwater ([main repository](https://github.com/kunalsdas/ghostwater)) compares government-reported Amrit Sarovar ponds with Sentinel-2 imagery and writes one result file per site. Night Watch reads those files (`<data>/sites/<id>.json`), calls the Ghostwater engine for re-checks, and uses the `stac-mcp` server from that repository. Verdict wording is the same as in Ghostwater.

Live viewer: https://kunalsdas.github.io/ghostwater/

This repository: https://github.com/kunalsdas/ghostwater-nightwatch

## The three agents

| Agent | Job | Tools |
|---|---|---|
| **Scout** | Reads `requests/queue.json`, then finds sites with new scenes since their last check (one small search per site; collection `sentinel-2-l2a`, `eo:cloud_cover < 70`) and writes a queue. Requested sites are searched first. | `fs_read`, `fs_write`, `execute_bash`, **stac-mcp** `search_scenes` (falls back to Earth Search directly) |
| **Analyst** | Re-runs the engine for queued sites only and diffs each new verdict and confidence against the previous one. | `fs_read`, `fs_write`, `execute_bash`, **stac-mcp** `site_verdict` (falls back to the site result file) |
| **Scribe** | Writes the night report. | `fs_read`, `fs_write`, `execute_bash` |

Verdicts: `ALIVE`, `PRE_EXISTING`, `GHOST`, `CANT_TELL`. The watchlist is ordered GHOST, CANT_TELL, ALIVE, PRE_EXISTING, with ties going to the site with more new scenes.

### Night report

Each run's report groups the sites it re-checked, in this order. Each group shows up to 5 sites, then a "+N more" line.

1. **Changed since last watch**: verdict or confidence changed compared with the previous run.
2. **Inspect first**: GHOST, high confidence, and `inspection_conducted` is "No" (not yet inspected on the Mission register). Control sites are left out.
3. **Coordinates need checking**: the site has a `location_note`.
4. **Could not judge**: CANT_TELL.

A run with no new images says "No new clear images since the last check."

### Site fields

Only `id`, `name`, `lat`, `lon` and `verdict` are needed. The backend and the page accept these optional fields, and ignore any that are missing or have an unexpected type: `kind` (`claim`, `lost_water`, `control`), `state`, `district`, `confidence`, `evidence` (`observed_seasons_after`, `wet_seasons_after`, `wet_seasons_before`, `valid_obs_count`, `sar_filled_seasons`), `footprint_source_detail`, `new_water_nearby` (`area_m2`, `centroid_offset_m`, `first_seen`), `location_note`, `inspection_conducted`, `thumb` (any image type), `frames`. Night Watch never builds image paths: the thumbnail is served from the `thumb` path exactly as written, and a neutral placeholder with the verdict icon is shown when there is none.

### Check requests

The "Request a check" link on a site opens a public GitHub issue titled `Check request: Sarovar <id>` with a fenced JSON block `{sarovar_id, state, district, lat, lon}`. The Scout reads the same objects from `requests/queue.json` (a JSON list). With the `gh` CLI installed and `GHOSTWATER_REPO=owner/name` set, `python3 backend/cli.py requests --refresh` rewrites that file from open issues labelled `check-request`. This is read-only: it runs `gh issue list` and never comments, closes or edits. Without `gh` or the variable, the file is used as it is. Requested ids that are not in the watchlist are reported as unmatched. The link only appears when `GHOSTWATER_REPO` is set.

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
- `GET /runs/latest`: latest run, stage status and counts (`queued`, `rechecked`, `moved`, `changed`, `failed`)
- `GET /digests`: digests, newest first
- `POST /check` with `{"max_sites": 5}`: starts Scout, Analyst, Scribe for up to N sites and returns `{"run_id": ...}`
- `GET /runs/<id>`: run status, queue, results and digest

The agents run the same stages from the command line: `python3 backend/cli.py requests|plan|scout|analyst|scribe`.

### Configuration

| Variable | Default |
|---|---|
| `GHOSTWATER_ROOT` | `../ghostwater` next to this repo |
| `GHOSTWATER_CLAIMS` | `$GHOSTWATER_ROOT/data/claims/assam_all.json` |
| `GHOSTWATER_DATA` | `$GHOSTWATER_ROOT/data` if it has `sites/`, else `$GHOSTWATER_ROOT/web/public/data` |
| `GHOSTWATER_REPO` | `kunalsdas/ghostwater`. `owner/name` of the repository that receives check requests |
| `NIGHTWATCH_REQUESTS` | `requests/queue.json` in this app |

Site results are read from `<data>/sites/<id>.json`, so the order is `GHOSTWATER_DATA/sites`, then `../ghostwater/data/sites`, then `../ghostwater/web/public/data/sites`. The watchlist also carries the optional fields listed above (null when a file lacks them) and a `request_url` pointing at `GHOSTWATER_REPO` (default `kunalsdas/ghostwater`).

State is stored in `state.json` in the app data directory (`KIROCREW_APP_DATA_DIR`, default `~/.kiro/crew/apps/ghostwater-nightwatch/data`). The engine needs `uv` and the Ghostwater engine dependencies. No secrets are needed.

## Scene search through MCP (stac-mcp)

Scout and Analyst use the `stac-mcp` server from the Ghostwater repo (`mcp/stac-mcp`): Scout calls `search_scenes`, Analyst calls `site_verdict` before the engine run. Both agents declare it under `mcpServers` in `agents/*.json`.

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
cd ui && npm test   # time formatter, Node 22.6+
```

Tests use fixtures only; nothing touches the network. Unit tests cover wording, queue building, digests, STAC parsing and the pipeline with fakes. Hypothesis properties check that the verdict diff is symmetric and idempotent and that digests never contain banned words.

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
