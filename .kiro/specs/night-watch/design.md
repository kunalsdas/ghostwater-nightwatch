# Night Watch — Design

## Overview

Night Watch runs a Scout → Analyst → Scribe pipeline, triggered by a button or a weekly cron, that finds Ghostwater watchlist sites with new Sentinel-2 scenes, re-runs the Ghostwater engine for those sites only, and writes a plain-language digest of verdict changes framed as inspection priority (see `requirements.md` 1–18). Round 2 adds an MCP-based path for Scout and Analyst alongside the existing direct-STAC/file-read path, five new optional site fields with two new digest lines, a `path` field recording which path supplied a run's scene counts, and a standalone UI preview for screenshots outside a Kiro Crew host (`requirements.md` 19–53).

## Architecture

```
cron / button → POST /check {max_sites}
  run record created (queued) → worker thread
    Scout   : for each watchlist site (priority order) STAC search → queue (site, new_scenes)
    Analyst : for each queued site (≤ N): snapshot previous verdict →
              uv run ghostwater precompute --ids <id> --force → read new verdict → diff
    Scribe  : build digest text from diffs → store digest
  run record finished (steps, counts, digest id)
```

## Components and Interfaces

`backend/nightwatch/` modules:

| Module | Responsibility | Pure |
|---|---|---|
| `verdicts.py` | verdict wording, banned-word scrub, normalise, `diff_verdicts`, `priority_key` | yes |
| `queue.py` | `build_queue(sites, scenes_by_site, max_sites)` | yes |
| `digest.py` | `build_digest(changes, rechecked, ...)` | yes |
| `stac.py` | build search body, parse items, count scenes after a time | body/parse pure, fetch impure |
| `engine.py` | run the engine CLI, read site JSON | no |
| `store.py` | atomic JSON state | no |
| `pipeline.py` | Scout/Analyst/Scribe orchestration with injectable fetch and engine | no |

`backend/server.py` is the HTTP layer (`/health`, `GET .../sites`, `GET .../digests`, `GET .../runs/<id>`, `POST .../check`); `backend/cli.py` exposes the same stages as subcommands for the agents. `ui/src/App.tsx` is the single UI component, calling the backend through `@kirocrew/app-sdk`'s `useAppApi`.

## Data Models

### `state.json`
```
{ "sites": {id: {last_checked, last_verdict, new_scenes, last_error}},
  "runs": {id: {...}}, "digests": [...], "changes": [...] }
```
Runs, digests and changes are capped so the file stays small.

### Site record (from `GET .../sites`, via `engine.py::read_site`)
`id`, `name`, `district`, `verdict` (list), `confidence`, `wording`, `evidence_line`, `last_checked`, `last_verdict`, `new_scenes`, `last_error`, `priority`.

## Decisions
- Standard library only, so the backend starts with no install step.
- The pipeline takes `fetch_scenes` and `run_engine` callables. Tests use fakes; production uses STAC and `uv`.
- Verdict identity is the tuple of verdicts in precedence order, so `["ALIVE","PRE_EXISTING"]` and `["PRE_EXISTING","ALIVE"]` are equal.
- Banned words are scrubbed in one function (`scrub`) that every user-facing string passes through.
- Agents run the same stages through `backend/cli.py`, passing files between stages, so the crew and the backend share one implementation.
- Only one run executes at a time; a second request while one is active returns the active run id.

## Priority
GHOST (0) < CANT_TELL (1) < ALIVE (2) < PRE_EXISTING (3); ties broken by more new scenes, then id.

---

# Round 2 — MCP Scout/Analyst, new site fields, standalone preview

Round 2 keeps the round 1 pipeline, modules and state shape unchanged (verified: `pipeline.py`, `verdicts.py`, `digest.py`, `queue.py`, `stac.py`, `engine.py`, `store.py`, `server.py` are the implementation this design extends). It adds: an MCP path alongside the direct STAC fallback for Scout and Analyst, five new optional site fields and digest lines for two of them, a `path` field on run records, and a standalone UI preview.

## Flow (round 2)

```
cron / button → POST /check {max_sites}
  run record created (queued, path: null) → worker thread
    Scout   : for each site (priority order):
                try search_scenes via STAC_MCP (@stac-mcp/search_scenes) →
                on unavailable/error: fall back to stac.fetch_new_scenes (direct) →
                record which path answered this site
              → queue (site, new_scenes), run.path = path used for the run's sites
    Analyst : for each queued site (≤ N):
                site_verdict (before) via STAC_MCP, else read site JSON file (source: "file")
                → uv run ghostwater precompute --ids <id> --force
                → site_verdict (after) via STAC_MCP, else read site JSON file
                → diff before/after
    Scribe  : build digest text from diffs, including new-field lines → store digest
  run record finished (steps, counts, digest id, path)
```

## MCP wiring

### Agent definitions (`agents/scout.json`, `agents/analyst.json`)

Verified against `kirocrew agent validate --print-schema`: agent JSON accepts `mcpServers` (object keyed by server name, each entry shaped like an `.kiro/settings/mcp.json` server — `command`, `args`, `env`, `disabled`, `autoApprove`) and a `tools` array where `@server` or `@server/tool` names MCP tools. A trial `stac-mcp` entry with `@stac-mcp/search_scenes` validated with 0 problems (Req 19, 23, 27).

Both agent files gain an `mcpServers.stac-mcp` entry matching the registration already documented in `../ghostwater/mcp/stac-mcp/README.md`:

```json
"mcpServers": {
  "stac-mcp": {
    "command": "uv",
    "args": ["--directory", "{{GHOSTWATER_ROOT}}/mcp/stac-mcp", "run", "python", "-m", "stac_mcp.server"],
    "env": { "STAC_MCP_SITES_DIR": "{{GHOSTWATER_ROOT}}/data/sites" },
    "disabled": false,
    "autoApprove": []
  }
}
```

`{{GHOSTWATER_ROOT}}` is the placeholder from Req 45/46 — never an absolute path in the committed file. `scout.json`'s `tools` array adds `"@stac-mcp/search_scenes"`; `analyst.json`'s adds `"@stac-mcp/site_verdict"` (Req 19, 23).

`STAC_MCP_SITES_DIR` is set to the same directory the backend resolves via `eng.load_config().sites_dir` (Req 26, 28), so `site_verdict`'s precedence rules (`stac_mcp/site_verdicts.py::normalize_verdicts` — CANT_TELL alone; ALIVE beats GHOST when both present) and the backend's own `normalize()` read identical files. Round 1's `load_config()` resolution order (`GHOSTWATER_DATA/sites`, then `<root>/data/sites`, then `<root>/web/public/data/sites`) is unchanged and is the value substituted for the placeholder (Req 28, 53).

### Placeholder resolution and `scripts/configure-mcp.sh` (Req 45–48)

Two layers, because it is unverified whether Kiro Crew expands environment variables inside `mcpServers.args`/`env` at agent-load time:

1. **Documented placeholder**: committed `agents/*.json` always contain the literal placeholder string (e.g. `{{GHOSTWATER_ROOT}}`), never an absolute path, and never read an environment variable directly inside the JSON (JSON has no interpolation syntax of its own, so this must be textual substitution by tooling, not runtime env expansion inside the args array).
2. **`scripts/configure-mcp.sh`**: a small shell script that reads `GHOSTWATER_ROOT` (defaulting the same way `backend/nightwatch/engine.py::load_config` does — `../ghostwater` relative to the app root), substitutes it for the placeholder in `agents/scout.json` and `agents/analyst.json`, and writes the result to a local override path (e.g. `agents/.local/scout.json`, `agents/.local/analyst.json`) that Kiro Crew is pointed at for local/dev runs. The script is idempotent — re-running it with a different `GHOSTWATER_ROOT` overwrites the override cleanly.

The override directory (e.g. `agents/.local/`) is added to `.gitignore` alongside the existing entries, so resolved absolute paths are never committed (Req 48). Round 1's `.gitignore` (`node_modules/`, `dist/`, `__pycache__/`, `.venv/`, `.env*`, `.DS_Store`, `.cache/`) gains one line, e.g. `agents/.local/`.

This script exists specifically to cover the case in Req 47 ("IF Kiro Crew does not expand environment variables..."); if a live run shows that `mcpServers` entries do get `$VAR`-style expansion, the placeholder substitution still works as a safe, verifiable fallback and costs nothing extra.

### Scout: MCP-first, direct fallback (Req 20–22)

`scout_stage` gains an `mcp_search` callable alongside the existing `fetch_scenes` (direct STAC). For each site in priority order:

1. Call `mcp_search(site, since)` → `search_scenes(lat, lon, start=since, end=now, max_cloud=70)`. On a dict with `error`, or on the MCP call raising (server unavailable, timeout), fall through to step 2.
2. Call `ctx.fetch_scenes(site, since)` (the existing round 1 direct implementation, unchanged body/parse/count logic in `stac.py`).
3. Whichever path answered is recorded per site (`"mcp"` or `"direct"`) in addition to the scene count.

Both paths feed the same `count_new`-equivalent rule: scenes strictly after `since`, cloud cover `< 70`, deduplicated by id (Req 22 — requirements 2–5 apply unchanged regardless of path). `search_scenes`'s own `max_cloud` default (20 in the MCP tool) is overridden to 70 to match Req 1/20.

### Analyst: `site_verdict` before/after, file fallback (Req 24, 25, 52)

`analyst_stage` calls, per queued site:

1. **Before**: `site_verdict(sid)` via STAC_MCP. On `error`/unavailable, read `ctx.read_site(sid)` from the file (as round 1 already does) and record `source: "file"` for the before snapshot.
2. Run the engine (unchanged `run_engine`).
3. **After**: `site_verdict(sid)` via STAC_MCP, called only once the engine subprocess has returned (Req 52 — never racing the file write). Same file fallback on error.
4. Diff before/after using the same `normalize()`/`diff_verdicts()` as round 1; `site_verdict`'s own verdict list is already precedence-ordered and exclusivity-applied (`stac_mcp/site_verdicts.py::normalize_verdicts`), which matches `verdicts.py::normalize`'s tuple identity closely enough that both representations compare equal once run through `normalize()`.

### `path` on run records (Req 49–51)

The run record gains a `path` field (`"mcp"` or `"direct"`), set from the path Scout actually used for that run's sites (when a run mixes sites answered by both paths, `path` reflects the majority/last-used path for display; per-site path is what drives the baseline rule below). `GET .../runs/<id>` returns it.

**Baseline rule (Req 50, 51)**: each site's state record gains a `count_path` field alongside `new_scenes`. A site's new-scene count is only compared against its own `last_checked` baseline when both were produced by the same path. If `count_path` for a site's stored state differs from the path that answered its current Scout check, the current count is treated as a fresh baseline (recorded with `last_checked` updated to now and `new_scenes` set to the newly observed count) rather than being diffed against the previous path's number — because scene counts from `search_scenes` and the direct Earth Search call are not guaranteed to enumerate scenes identically (different field projections, pagination, or limits could count differently for the same window).

## Backend: data directory and new site fields

### Resolution order (unchanged, reaffirmed) — Req 28, 53

`engine.py::load_config` already implements exactly this order: `GHOSTWATER_DATA/sites` (explicit override) → `<GHOSTWATER_ROOT>/data/sites` → `<GHOSTWATER_ROOT>/web/public/data/sites`. Verified against `../ghostwater/web/public/data/sites/DEMO-*.json` (present) and the absence of `../ghostwater/data/sites` in this checkout — the fallback chain is exercised, not theoretical. Round 2 makes no change to this order; when the engine later populates `data/sites`, resolution still prefers it over `web/public/data/sites` automatically, with no code change needed (Req 53).

### New site fields (Req 29, 30, 44)

`engine.py::read_site` is extended to copy five more optional fields straight from the site JSON, each defaulting to `None`/`null` when absent:

| Field | Shape | Notes |
|---|---|---|
| `new_water_nearby` | `{area_m2: float, centroid_offset_m: float, first_seen: "YYYY-MM", before_frequency: float, after_frequency: float}` or `null` | |
| `location_agreement` | `{pdf_vs_portal_m: float \| null, used: "portal" \| "pdf"}` | the object itself may be present with `pdf_vs_portal_m: null` |
| `inspection_conducted` | `"Yes"` or `"No"` | |
| `success_story` | `bool` | |
| `footprint_source_detail` | `str` | e.g. `"snapped_after_water"` |

No validation beyond type-tolerant reads is added — a field with an unexpected shape is passed through as-is (consistent with round 1's existing tolerance of missing `evidence` keys) since Req 29/30 only require presence-or-null, not schema enforcement. `GET .../sites` includes these five keys on every site row.

### Digest lines (Req 31–35)

`digest.py` gains two line-builders, only emitted when the field is non-null, placed next to the site's existing evidence/confidence line (`verdict_sentence` + `evidence_line`) in the per-site change block (Req 33):

- `new_water_nearby` present → `"outline re-anchored to water that appeared after construction ({round(centroid_offset_m)} m from the reported point)"`.
- `location_agreement.pdf_vs_portal_m` not null → `"location sources differ by {round(pdf_vs_portal_m)} m"`.

Both lines, and the existing `name`/`footprint_source_detail`/any other copied text, pass through `scrub()` (Req 34) — the existing single choke-point every user-facing string already passes through (`verdicts.py::scrub`). `inspection_conducted == "Yes"` adds a neutral sentence (e.g. `"{sid}: inspection already conducted."`) without changing the site's position in the priority-ordered list (Req 35 — priority ordering stays driven solely by `priority_key`, untouched by these fields).

## UI: new fields and standalone preview

### Watchlist display (Req 36)

`App.tsx`'s `Site` interface gains the five new optional fields; the watchlist table's verdict cell gains the two conditional lines (reanchor offset, source disagreement) and the inspection-conducted note, rendered beside the existing `evidence_line`/`wording`, matching round 1's existing per-row layout.

### Standalone preview (Req 37–41)

Today `App.tsx` imports `useAppApi` from `@kirocrew/app-sdk` (a peer dependency, not installed in `ui/node_modules` — verified). The standalone preview needs the built UI to run in a plain browser against the real backend without that host.

- **`ui/vite.config.preview.ts`** (or a mode-gated branch of the existing `vite.config.ts`): a second, non-library Vite config that serves `src/App.tsx` as a normal app (an `index.html` entry mounting `<GhostwaterNightWatch />`) instead of building the `es` library bundle, so `vite` (dev server) can serve it directly.
- **Mock module for `@kirocrew/app-sdk`**: a small local file (e.g. `ui/preview/mock-app-sdk.ts`) exporting a `useAppApi()` that returns `{ get, post }` implemented with `fetch` against `http://127.0.0.1:5288/api/apps/ghostwater-nightwatch` (Req 38) — the same `BASE` path constant `App.tsx` already uses, so no component code changes. Vite's `resolve.alias` maps `@kirocrew/app-sdk` to this mock only in the preview config, leaving the library build's `external` entry for the real package untouched.
- **`npm run preview:standalone`** script in `ui/package.json`: starts the preview Vite dev server. Before starting, it checks port 5288 is free (Req 40) — if occupied, the script exits non-zero with a message naming the port (e.g. `"Port 5288 is already in use; stop that process or free the port before running the preview."`) instead of silently picking another port, because 5288 is the contract the mock SDK is hard-coded to call.
- The real backend (`backend/server.py`) is started separately by the developer on port 5288 (`PORT=5288 python3 backend/server.py`), not launched by the npm script — this keeps the preview script simple and matches round 1's "standard library only, no install step" backend philosophy. The README documents both commands (Req 41).
- Because the preview page is a plain browser origin different from `127.0.0.1:5288`, the backend needs permissive CORS headers for this preview case only; `server.py`'s `_json` response helper gains an `Access-Control-Allow-Origin: *` header (safe here — this backend has no auth, no secrets, and is bound to `127.0.0.1`) so the standalone preview's `fetch` calls succeed.
- The attribution string is already rendered by `App.tsx` unconditionally at the bottom of the page (verified, line ~`<div>...{ATTRIBUTION}</div>` near the end of the component) — the standalone preview shows it with no extra work (Req 39).

The README gains a short section documenting `npm run preview:standalone`, the fixed port 5288, starting the backend on that port, and the intended use (taking screenshots of the UI without a Kiro Crew host) (Req 41).

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — a formal statement about what the system should do.*

### Property 4: Banned-word scrub covers all new text surfaces

For any site name, `footprint_source_detail` string, or other free-text value copied from source data (including values injected into the new site fields), and for any digest built from results containing that text, the digest's `headline` and every line in `lines` contain no banned word. This extends round 1's `scrub` guarantee (Req 11) to the new round 2 text surfaces.

**Validates: Requirements 34, 42**

### Property 5: Path-baseline rule prevents cross-path comparison

For any site state with a stored `(new_scenes, count_path)` pair and any new Scout observation `(new_scenes', path')`, if `count_path != path'`, the resulting state treats `new_scenes'` as a fresh baseline (the stored `new_scenes` becomes `new_scenes'` and `count_path` becomes `path'`) rather than being compared against the stale-path count; if `count_path == path'`, the comparison proceeds as in round 1.

**Validates: Requirements 50, 51**

### Property 6: Data sites directory resolution order is stable

For any combination of `GHOSTWATER_DATA` being set or unset, and `<root>/data/sites` existing or not, the resolved sites directory equals the first of `GHOSTWATER_DATA/sites`, `<root>/data/sites`, `<root>/web/public/data/sites` that exists, in that order, matching round 1's `load_config` unchanged — adding a `data/sites` directory where none existed before does not change the resolved path for any case where `GHOSTWATER_DATA` was already set.

**Validates: Requirements 28, 53**

### Property 7: New site fields pass through or default to null

For any site JSON containing any subset of `new_water_nearby`, `location_agreement`, `inspection_conducted`, `success_story`, `footprint_source_detail` with valid shapes, and omitting the rest, `read_site`'s output carries each present field through unchanged and sets each absent field to `null`.

**Validates: Requirements 29, 30, 44**

### Property 8: Conditional digest lines appear with rounded offsets

For any Analyst result whose site record has a non-null `new_water_nearby.centroid_offset_m` or a non-null `location_agreement.pdf_vs_portal_m`, the built digest contains, for each such non-null value, a line with that value rounded to the nearest metre; when a value is null, no corresponding line is emitted for that field.

**Validates: Requirements 31, 32**

## Error Handling

Round 1 (unchanged): a failed STAC call for a site is caught in `scout_stage`, scrubbed, and recorded as `last_error` for that site only — the scan continues with remaining sites (Req 4). A failed engine run is caught in `analyst_stage`, the site keeps its previous verdict, and the error is scrubbed and recorded (Req 8). An uncaught exception anywhere in `execute_run` is caught at the top level, scrubbed, and sets the run's `status` to `failed` with an `error` message.

Round 2 additions: an MCP call (`search_scenes` or `site_verdict`) that raises, times out, or returns a `{"error": ...}` payload is treated exactly like a STAC/engine failure for that single site or step — it does not fail the whole run, and the code falls back to the direct STAC path (Scout) or the site JSON file (Analyst), recording which path/source answered. A `scripts/configure-mcp.sh` run with no `GHOSTWATER_ROOT` set and no default resolvable falls back to the same default `../ghostwater` that `engine.py::load_config` uses, so behavior stays consistent between the backend and the agent MCP wiring. The standalone preview's port check exits with a clear, named-port message rather than silently rebinding (Req 40). All error and status strings, in both rounds, pass through `scrub()` before being stored or returned (Req 11, 34).

## Testing Strategy

- **Unit tests**: `scripts/configure-mcp.sh` placeholder substitution (one example, run against a temp copy of the agent JSON); MCP-unavailable fallback paths for Scout and Analyst (mock the MCP call raising, and returning `{"error": ...}`, assert fallback to direct/file); digest line presence/absence for each of the five new fields, including the `inspection_conducted` note; CORS header presence on a sample response; port-in-use exit message for `preview:standalone`.
- **Property tests** (`hypothesis`, extending `backend/tests/test_properties.py`, 100+ iterations each, tagged per the format below):
  - **Feature: night-watch, Property 4: banned-word scrub covers all new text surfaces** — generate random site records including the five new fields with embedded banned words, build a digest, assert `contains_banned` is false on the full digest text.
  - **Feature: night-watch, Property 5: path-baseline rule prevents cross-path comparison** — generate random `(new_scenes, count_path)` state and `(new_scenes', path')` observations, apply the round 2 update rule, assert the baseline-reset and same-path-comparison cases match the property statement.
  - **Feature: night-watch, Property 6: data sites directory resolution order is stable** — generate random combinations of `GHOSTWATER_DATA` set/unset and directory existence (using temp dirs), assert `load_config().sites_dir` matches the expected first-existing entry.
  - **Feature: night-watch, Property 7: new site fields pass through or default to null** — generate random site JSON with random subsets of the five new fields set to valid values and the rest omitted, assert `read_site`'s output matches present values and nulls out absent ones.
  - **Feature: night-watch, Property 8: conditional digest lines appear with rounded offsets** — generate random Analyst results with random (possibly null) `centroid_offset_m` and `pdf_vs_portal_m` values, assert the built digest's lines contain the correctly-rounded line iff the value is non-null.
- **Integration/example tests**: a live-optional smoke test calling `search_scenes`/`site_verdict` through STAC_MCP when available (skipped by default, mirroring `stac-mcp`'s own `STAC_MCP_LIVE=1` gating); `kirocrew agent validate agents` run as a CI/manual check for 0 problems (Req 27); example tests for the MCP-unavailable/error fallback branches (Scout and Analyst, Req 20, 21, 24, 25); an example test asserting `inspection_conducted` doesn't change sort order (Req 35); an example test asserting `site_verdict`-after is called only once the engine subprocess returns (Req 52); an example test asserting `run.path` matches the path Scout used (Req 49); and a `configure-mcp.sh` unit test run against a few representative `GHOSTWATER_ROOT` values, including one containing spaces (Req 47) — not a property test, since shell-subprocess cost argues against 100+ iterations for this narrow substitution logic.
