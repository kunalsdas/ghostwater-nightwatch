# GHOSTWATER NIGHT WATCH — Tech

## Stack
- **Backend:** Python, standard library only (`http.server`, `urllib`, `subprocess`, `json`). Runs on Python 3.10+. Tests use `pytest` and `hypothesis`.
- **UI:** React + Vite, built as a library to `ui/dist/index.mjs`, using `@kirocrew/app-sdk` (`useAppApi`). Strict TypeScript, no `any`.
- **Agents:** `agents/*.json` (Scout, Analyst, Scribe) and the skill `skills/ghostwater-verdicts`.
- **Cron:** weekly (`every: 604800`) in `app.json`.

## Layout
- `backend/nightwatch/` pure logic: `verdicts.py` (wording, banned words, diff, priority), `queue.py`, `digest.py`, `stac.py`, `engine.py`, `store.py`, `pipeline.py`.
- `backend/server.py` HTTP layer. `backend/cli.py` stage commands used by the agents.
- `backend/tests/` pytest and hypothesis.

## Config
- `GHOSTWATER_ROOT` (default `../ghostwater` relative to this app). Engine runs as `cd $GHOSTWATER_ROOT/engine && uv run ghostwater precompute --claims <file> --out <dir> --ids <ids> --force`.
- `GHOSTWATER_CLAIMS` (default `$GHOSTWATER_ROOT/data/claims/assam_all.json`).
- `GHOSTWATER_DATA` (default `$GHOSTWATER_ROOT/data` if it has `sites/`, else `$GHOSTWATER_ROOT/web/public/data`). Site results are `<data>/sites/<id>.json`.
- State: `$KIROCREW_APP_DATA_DIR/state.json`, falling back to `~/.kiro/crew/apps/ghostwater-nightwatch/data`.

## STAC
`https://earth-search.aws.element84.com/v1/search`, collection `sentinel-2-l2a`, `query: {"eo:cloud_cover": {"lt": 70}}`, one small bbox search per site, `limit` small, `datetime` from the last check.

## Attribution (exact string)
**"Contains modified Copernicus Sentinel data 2017–2026"**

## Secrets
None are needed. Never write any to the repo.
