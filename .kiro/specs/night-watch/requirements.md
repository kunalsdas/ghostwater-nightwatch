# Requirements Document

## Introduction

Night Watch keeps watching every pond in the Ghostwater watchlist. It finds sites with new Sentinel-2 scenes, re-runs the Ghostwater engine for those sites only, and writes a plain-language digest of verdict changes, framed as inspection priority. Round 2 adds an MCP-based Scout and Analyst, new site fields, new digest lines and a standalone UI preview.

## Glossary
- **Site**: a pond with a Ghostwater result file `sites/<id>.json`.
- **Check**: one Scout → Analyst → Scribe run.
- **New scene**: a Sentinel-2 L2A item with cloud cover below 70% dated after the site's last check.

## Requirements

1. WHEN a check is requested, THE Scout SHALL query Earth Search STAC once per site, using a small bounding box, collection `sentinel-2-l2a`, and `eo:cloud_cover < 70`.
2. THE Scout SHALL count only scenes dated after the site's `last_checked` time (or the result file's modification time if the site was never checked).
3. WHEN a site has at least one new scene, THE Scout SHALL add it to the queue; WHEN it has none, THE Scout SHALL leave it out.
4. IF a STAC request fails for a site, THEN THE Scout SHALL record the error for that site and continue with the next site.
5. THE check SHALL process at most N queued sites, taking those with the highest inspection priority first.
6. THE Analyst SHALL re-run the Ghostwater engine only for queued sites and SHALL keep the previous verdict before the engine overwrites it.
7. WHEN the new verdict set differs from the previous one, THE Analyst SHALL record a verdict change with the from and to values and the number of new scenes.
8. IF the engine fails for a site, THEN THE Analyst SHALL mark the site failed, keep its previous verdict, and continue.
9. THE Scribe SHALL write a digest that states how many sites were re-checked and lists each verdict change in plain language.
10. THE Scribe SHALL use the exact verdict wording from `voice-and-ethics.md` and SHALL show evidence counts and confidence next to a verdict.
11. THE system SHALL NOT output any banned word (fraud, scam, corrupt, fake, theft, cheat, scandal) in digests, queue notes, errors or UI copy.
12. WHEN a check is started, THE backend SHALL return a run id immediately and SHALL expose run status at `GET /api/apps/ghostwater-nightwatch/runs/<id>`.
13. THE backend SHALL expose `/health`, `GET .../sites`, `GET .../digests` and `POST .../check`.
14. THE backend SHALL store state in a JSON file in the app data directory and SHALL write it atomically.
15. THE UI SHALL show a watchlist sorted by inspection priority, a "Run night watch now" button, the latest digest and a verdict-change timeline.
16. THE UI SHALL show "Contains modified Copernicus Sentinel data 2017–2026".
17. THE app manifest SHALL declare a weekly cron (`every: 604800`) whose message asks the crew to run the night watch.
18. FOR ALL verdict pairs (a, b), THE diff SHALL be absent when a equals b, and diff(b, a) SHALL swap the from and to of diff(a, b).

## Round 2 — Additional Glossary
- **STAC_MCP**: the stdio MCP server at `../ghostwater/mcp/stac-mcp` (module `stac_mcp.server`), exposing `search_scenes`, `point_timeseries`, `scene_preview` and `site_verdict`.
- **Direct STAC fallback**: the backend's own Earth Search search in `stac.py`, used when STAC_MCP is unavailable.
- **Data sites directory**: the directory holding `<id>.json` site result files.
- **Standalone preview**: the built UI served in a normal browser with a mocked host SDK and the real backend on port 5288.
- **Outline offset**: `new_water_nearby.centroid_offset_m`, the distance in metres between the reported point and the water that appeared after construction.
- **Source offset**: `location_agreement.pdf_vs_portal_m`, the distance in metres between the PDF and portal locations of a site.
- **Path**: the source that supplied scene counts for a run, either `mcp` (STAC_MCP) or `direct` (direct STAC fallback).

## Round 2 — Requirements

19. THE Scout agent definition SHALL declare STAC_MCP under `mcpServers` in `agents/scout.json` and SHALL list `@stac-mcp/search_scenes` in its `tools`.
20. WHEN STAC_MCP is available, THE Scout SHALL find new scenes by calling `search_scenes` once per site with `max_cloud` of 70 and a start date taken from the site's `last_checked` time.
21. IF STAC_MCP is unavailable or a `search_scenes` call returns an `error`, THEN THE Scout SHALL fall back to the direct STAC fallback for that site and SHALL record which path answered (`mcp` or `direct`).
22. THE Scout SHALL apply requirements 2 to 5 unchanged to scene counts regardless of which path returned them.
23. THE Analyst agent definition SHALL declare STAC_MCP under `mcpServers` and SHALL list `@stac-mcp/site_verdict` in its `tools`.
24. WHEN the Analyst re-checks a queued site, THE Analyst SHALL call `site_verdict` before the engine run and again after it, and SHALL compare the two results for the before and after verdicts.
25. IF `site_verdict` is unavailable or returns an `error`, THEN THE Analyst SHALL read the verdict from the site result file and SHALL record that the file was the source.
26. THE STAC_MCP entry in each agent definition SHALL set `STAC_MCP_SITES_DIR` to the data sites directory the backend resolves, so that `site_verdict` and the backend read the same files. The entry SHALL use the placeholder defined in requirement 45 instead of an absolute path.
27. WHEN `kirocrew agent validate agents` runs, THE agent definitions SHALL report 0 problems.
28. THE backend SHALL resolve the data sites directory in this order: `GHOSTWATER_DATA/sites`, then `../ghostwater/data/sites`, then `../ghostwater/web/public/data/sites`, choosing the first that exists.
29. WHEN a site result file contains `inspection_conducted`, `location_agreement`, `success_story`, `new_water_nearby` or `footprint_source_detail`, THE backend SHALL keep each field on the site record, with the shape defined in requirement 44, and return it from `GET .../sites`.
30. WHEN a site result file omits any of those fields, THE backend SHALL return the site record with that field set to null.
31. WHEN a site's `new_water_nearby` is not null, THE Scribe SHALL write the line "outline re-anchored to water that appeared after construction (N m from the reported point)" with N set to `new_water_nearby.centroid_offset_m` rounded to the nearest metre.
32. WHEN a site's `location_agreement.pdf_vs_portal_m` is not null, THE Scribe SHALL write the line "location sources differ by N m" with N set to `location_agreement.pdf_vs_portal_m` rounded to the nearest metre.
33. THE Scribe SHALL place the lines from requirements 31 and 32 next to the site's evidence counts and confidence level.
34. THE digest SHALL contain no word from the banned-word list, FOR ALL site names, `footprint_source_detail` values and other text copied from source data.
35. WHEN `inspection_conducted` is present for a site, THE Scribe SHALL state that fact in neutral wording and SHALL keep the site in inspection priority order.
36. THE UI SHALL display the new site fields in the watchlist with the evidence counts and confidence level beside each verdict.
37. WHEN `npm run preview:standalone` runs in `ui/`, THE UI package SHALL serve the built UI with a mocked host SDK and SHALL use the real backend on port 5288.
38. THE mocked host SDK SHALL route UI API calls to `http://127.0.0.1:5288/api/apps/ghostwater-nightwatch`.
39. THE standalone preview SHALL display the attribution "Contains modified Copernicus Sentinel data 2017–2026".
40. IF port 5288 is already in use, THEN THE standalone preview SHALL exit with a message naming the port.
41. THE README SHALL document `npm run preview:standalone`, the fixed port 5288 and the screenshot use case.
42. WHEN the backend tests run, THE test suite SHALL pass, including a property that no banned word appears in any digest built from generated site names and new site fields.
43. WHEN `npm run build` runs in `ui/`, THE build SHALL complete without errors and without TypeScript `any`.
44. THE backend SHALL treat the new site fields as having these shapes:
    - `new_water_nearby`: an object `{area_m2: float, centroid_offset_m: float, first_seen: "YYYY-MM", before_frequency: float, after_frequency: float}`, or null.
    - `location_agreement`: an object `{pdf_vs_portal_m: float or null, used: "portal" or "pdf"}`.
    - `inspection_conducted`: "Yes" or "No".
    - `success_story`: a boolean.
    - `footprint_source_detail`: a string, for example "snapped_after_water".
45. THE files `agents/*.json` SHALL contain no absolute user paths and SHALL use a documented placeholder for the Ghostwater location, resolved at install or run time from `GHOSTWATER_ROOT`.
46. THE README SHALL document the placeholder from requirement 45 and how `GHOSTWATER_ROOT` resolves it.
47. IF Kiro Crew does not expand environment variables in `mcpServers` `args` (to be verified by a live run), THEN THE repository SHALL provide `scripts/configure-mcp.sh`, which writes a local agents override containing absolute paths resolved from `GHOSTWATER_ROOT`.
48. THE repository `.gitignore` SHALL list the local agents override written by `scripts/configure-mcp.sh`, so that absolute paths are never committed.
49. WHEN a check runs, THE backend SHALL record on the run which path supplied scene counts (`mcp` or `direct`), and SHALL show that value in the run status.
50. THE backend SHALL NOT compare scene counts obtained through different paths, and the Scout SHALL use the same path for a site's count and the `last_checked` baseline it is compared with.
51. IF a site's previous count was recorded through a different path than the current one, THEN THE Scout SHALL treat the current count as a new baseline for that site.
52. THE Analyst SHALL call `site_verdict` for the "after" result only after the engine run for that site has finished.
53. THE backend SHALL keep the data sites resolution order of requirement 28 unchanged when `data/sites` becomes available from the engine.

## Round 2 — Findings on MCP support (verified, not assumed)

- `kirocrew agent validate --print-schema` lists `mcpServers` (object keyed by server name), `includeMcpJson`, and a `tools` array in which `@server` and `@server/tool` name MCP tools. A trial spec with a `stac-mcp` stdio entry (`command`, `args`, `env`) and `@stac-mcp/search_scenes` validated with 0 problems.
- `kirocrew app mcp <name>` runs an app's own MCP server on stdio for kiro-cli. It is not a way to attach STAC_MCP to this app, so it is not used here.
- `app.json` has no MCP field. MCP is attached only through the agent definitions (`mcpServers`) or the `mcp.json` files that `includeMcpJson` mounts.
- Current `agents/*.json` use only `name`, `model`, `description`, `prompt`, `tools`, `resources`, and validate with 0 problems.
