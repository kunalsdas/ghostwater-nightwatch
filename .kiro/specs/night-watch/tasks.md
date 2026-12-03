# Implementation Plan: Night Watch

## Overview

Round 1 (tasks 1–12) is complete. Round 2 (tasks 13–20) adds the MCP-based Scout and Analyst, the new site fields and digest lines, agent and MCP configuration, the standalone UI preview, and final verification.

## Tasks

- [x] 1. Pure logic: `verdicts.py` (wording, scrub, diff, priority) — Req 10, 11, 18
- [x] 2. `queue.py` queue building with priority and cap — Req 3, 5
- [x] 3. `digest.py` digest wording — Req 9, 10, 11
- [x] 4. `stac.py` search body, parsing, scene counting — Req 1, 2, 4
- [x] 5. `engine.py` and `store.py` — Req 6, 14
- [x] 6. `pipeline.py` Scout/Analyst/Scribe — Req 3–9
- [x] 7. Unit tests and Hypothesis properties — Req 11, 18
- [x] 8. `server.py` endpoints and `cli.py` — Req 12, 13
- [x] 9. Agents and skill — Scout, Analyst, Scribe, ghostwater-verdicts
- [x] 10. UI page — Req 15, 16
- [x] 11. `app.json` cron, author, tags — Req 17
- [x] 12. README, build, test, install, enable

- [ ] 13. New site fields in the backend
  - [ ] 13.1 Extend `engine.py::read_site` with the five new optional fields
    - Copy `inspection_conducted`, `location_agreement`, `success_story`, `new_water_nearby`, `footprint_source_detail` from the site JSON, defaulting each to `None` when absent
    - Pass unexpected shapes through unchanged; include all five keys on every row of `GET .../sites`
    - Leave the `load_config` sites directory resolution order unchanged
    - _Requirements: 28, 29, 30, 44, 53_

  - [ ]* 13.2 Write property test for new site field pass-through
    - **Property 7: New site fields pass through or default to null**
    - **Validates: Requirements 29, 30, 44**

  - [ ]* 13.3 Write property test for data sites directory resolution order
    - **Property 6: Data sites directory resolution order is stable**
    - Use temp dirs and monkeypatched `GHOSTWATER_DATA` / `GHOSTWATER_ROOT`
    - **Validates: Requirements 28, 53**

- [ ] 14. Digest lines for the new fields
  - [ ] 14.1 Add the new lines to `digest.py`
    - Emit "outline re-anchored to water that appeared after construction (N m from the reported point)" when `new_water_nearby` is not null, with N rounded to the nearest metre
    - Emit "location sources differ by N m" when `location_agreement.pdf_vs_portal_m` is not null, with N rounded
    - Place both lines next to the site's evidence counts and confidence level
    - Add a neutral "inspection already conducted" sentence when `inspection_conducted` is "Yes", without changing priority order
    - Pass site names, `footprint_source_detail` and every new line through `scrub()`
    - _Requirements: 31, 32, 33, 34, 35_

  - [ ]* 14.2 Write property test for conditional digest lines
    - **Property 8: Conditional digest lines appear with rounded offsets**
    - **Validates: Requirements 31, 32**

  - [ ]* 14.3 Write property test for banned-word scrub on new text surfaces
    - **Property 4: Banned-word scrub covers all new text surfaces**
    - Generate site names, `footprint_source_detail` and new fields containing banned words; assert the digest headline and every line are clean
    - **Validates: Requirements 34, 42**

- [ ] 15. MCP-first Scout and Analyst with run path
  - [ ] 15.1 Implement MCP-first Scout with direct fallback and path baseline rule in `pipeline.py`
    - Add an injectable `mcp_search(site, since)` that calls `search_scenes` with `max_cloud` 70 and a start date from `last_checked`
    - On an `error` payload or a raised exception, fall back to `fetch_scenes` and record `mcp` or `direct` per site
    - Apply the existing scene counting, queue and cap rules unchanged to both paths
    - Store `count_path` on each site state; when it differs from the current path, treat the current count as a new baseline and update `last_checked`
    - Record the run's `path`
    - _Requirements: 20, 21, 22, 49, 50, 51_

  - [ ]* 15.2 Write property test for the path baseline rule
    - **Property 5: Path-baseline rule prevents cross-path comparison**
    - **Validates: Requirements 50, 51**

  - [ ] 15.3 Implement Analyst before/after `site_verdict` in `pipeline.py`
    - Add an injectable `mcp_verdict(site_id)`; call it before the engine run and again only after the engine has returned
    - On an `error` or unavailable server, read the verdict from the site result file and record `source: "file"`
    - Diff before and after with the existing `normalize()` and `diff_verdicts()`
    - _Requirements: 24, 25, 52_

  - [ ] 15.4 Expose `path` and permissive CORS in `server.py`, and wire MCP callables in `cli.py`
    - Return `path` in `GET .../runs/<id>`
    - Add `Access-Control-Allow-Origin: *` to the JSON response helper and handle `OPTIONS` preflight
    - Scrub all new status strings
    - _Requirements: 11, 34, 37, 49_

  - [ ]* 15.5 Write unit tests for MCP fallback and ordering
    - Scout falls back when MCP raises and when it returns `error`; `path` recorded per site and on the run
    - Analyst falls back to the file with `source: "file"`; `site_verdict` "after" is called only after the engine returns
    - `inspection_conducted` does not change sort order; CORS header present on a sample response
    - _Requirements: 20, 21, 24, 25, 35, 49, 52_

- [ ] 16. Agents and MCP configuration
  - [ ] 16.1 Update `agents/scout.json` and `agents/analyst.json`
    - Add `mcpServers.stac-mcp` (stdio, `uv --directory {{GHOSTWATER_ROOT}}/mcp/stac-mcp run python -m stac_mcp.server`) with `env.STAC_MCP_SITES_DIR` set to `{{GHOSTWATER_ROOT}}/data/sites`
    - Add `@stac-mcp/search_scenes` to Scout `tools` and `@stac-mcp/site_verdict` to Analyst `tools`
    - Use only the placeholder, no absolute user paths
    - Update prompts to describe MCP-first with direct and file fallback
    - _Requirements: 19, 23, 26, 27, 45_

  - [ ] 16.2 Add `scripts/configure-mcp.sh` and update `.gitignore`
    - Read `GHOSTWATER_ROOT` (default `../ghostwater` relative to the app root), substitute the placeholder, and write overrides to `agents/.local/`
    - Quote paths so values containing spaces work; make re-runs idempotent
    - Add `agents/.local/` to `.gitignore`
    - _Requirements: 47, 48_

- [ ] 17. UI changes
  - [ ] 17.1 Show the new fields in `ui/src/App.tsx`
    - Extend the `Site` interface with the five optional fields, with no `any`
    - Show the re-anchor and source-offset lines and the inspection note beside each verdict's evidence counts and confidence level
    - _Requirements: 36, 43_

  - [ ] 17.2 Add the standalone preview
    - Add `ui/vite.config.preview.ts`, an `index.html` entry mounting the app, and `ui/preview/mock-app-sdk.ts` with a `useAppApi()` that calls `http://127.0.0.1:5288/api/apps/ghostwater-nightwatch`
    - Alias `@kirocrew/app-sdk` to the mock only in the preview config
    - Add the `preview:standalone` script in `ui/package.json`, with a port 5288 check that exits non-zero with a message naming the port
    - Keep the attribution "Contains modified Copernicus Sentinel data 2017–2026" visible
    - _Requirements: 37, 38, 39, 40_

- [ ] 18. README
  - [ ] 18.1 Document round 2 in `README.md`
    - Document `npm run preview:standalone`, fixed port 5288, starting the backend on that port, and the screenshot use case
    - Document the `{{GHOSTWATER_ROOT}}` placeholder, how `GHOSTWATER_ROOT` resolves it, and `scripts/configure-mcp.sh`
    - _Requirements: 41, 46_

- [ ] 19. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 20. Final verification
  - [ ] 20.1 Run the backend tests
    - Run `python3 -m pytest backend/tests` and fix any failures, including the banned-word property
    - _Requirements: 42_

  - [ ] 20.2 Run the UI build
    - Run `npm run build` in `ui/`; confirm no errors and no TypeScript `any`
    - Run `kirocrew agent validate agents` if available and confirm 0 problems
    - _Requirements: 27, 43_

  - [ ] 20.3 Run a one-time standalone preview check on port 5288
    - Start the backend with `PORT=5288`, then start `npm run preview:standalone` in `ui/`, both in the background
    - Confirm `GET http://127.0.0.1:5288/health` and `GET .../sites` respond, the preview page loads, and the page contains the attribution text
    - Confirm a second start reports port 5288 in use
    - Stop both processes when done so nothing is left running on port 5288
    - _Requirements: 37, 38, 39, 40_

## Round 3: UI polish

- [x] 21. Backend read-only endpoints
  - [x] 21.1 `GET .../runs/latest` returns the latest run, one status row per stage (status, items, data path, time) and counts
  - [x] 21.2 `GET .../media/<path>` serves thumbnails from the resolved data dir (image extensions only, no path escape); sites rows carry `thumb_url`
  - [x] 21.3 Backend tests for both endpoints' helpers (media path guard, thumb pass-through)
- [x] 22. Showcase UI
  - [x] 22.1 Agent pipeline strip: Scout → Analyst → Scribe with status, last run, items, data path; animated connector while running, honours prefers-reduced-motion
  - [x] 22.2 Human verdict labels (Water confirmed, No water seen, Water before 2022, Can't tell); exact sentences kept in the summary line
  - [x] 22.3 Watchlist rows: 48px thumbnail, neutral chips, verdict-change arrow
  - [x] 22.4 Night report digest card with timestamp, counts, change lines, empty state
  - [x] 22.5 Header wordmark, next weekly run, run button with spinner; footer attribution
  - [x] 22.6 Ghostwater look: #07090D, Cormorant Garamond (served by the preview from the Ghostwater fonts dir, serif fallback), Inter body
- [x] 23. Build, run backend tests, screenshot the standalone preview to `ui/preview/screenshot.png` (gitignored), stop it

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Round 1 tasks (1–12) are complete and unchanged
- Each task references specific requirements for traceability
- Property tests 4–8 validate the design's correctness properties for round 2
- No commit steps are included

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["13.1", "16.1", "16.2", "17.2"] },
    { "id": 1, "tasks": ["13.2", "14.1", "15.1", "17.1"] },
    { "id": 2, "tasks": ["13.3", "15.3"] },
    { "id": 3, "tasks": ["14.2", "15.4"] },
    { "id": 4, "tasks": ["14.3", "15.5"] },
    { "id": 5, "tasks": ["15.2", "18.1"] },
    { "id": 6, "tasks": ["19"] },
    { "id": 7, "tasks": ["20.1", "20.2"] },
    { "id": 8, "tasks": ["20.3"] }
  ]
}
```
