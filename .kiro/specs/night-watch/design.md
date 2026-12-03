# Night Watch — Design

## Flow
```
cron / button → POST /check {max_sites}
  run record created (queued) → worker thread
    Scout   : for each watchlist site (priority order) STAC search → queue (site, new_scenes)
    Analyst : for each queued site (≤ N): snapshot previous verdict →
              uv run ghostwater precompute --ids <id> --force → read new verdict → diff
    Scribe  : build digest text from diffs → store digest
  run record finished (steps, counts, digest id)
```

## Modules (`backend/nightwatch/`)
| Module | Responsibility | Pure |
|---|---|---|
| `verdicts.py` | verdict wording, banned-word scrub, normalise, `diff_verdicts`, `priority_key` | yes |
| `queue.py` | `build_queue(sites, scenes_by_site, max_sites)` | yes |
| `digest.py` | `build_digest(changes, rechecked, ...)` | yes |
| `stac.py` | build search body, parse items, count scenes after a time | body/parse pure, fetch impure |
| `engine.py` | run the engine CLI, read site JSON | no |
| `store.py` | atomic JSON state | no |
| `pipeline.py` | Scout/Analyst/Scribe orchestration with injectable fetch and engine | no |

## State (`state.json`)
```
{ "sites": {id: {last_checked, last_verdict, new_scenes, last_error}},
  "runs": {id: {...}}, "digests": [...], "changes": [...] }
```
Runs, digests and changes are capped so the file stays small.

## Decisions
- Standard library only, so the backend starts with no install step.
- The pipeline takes `fetch_scenes` and `run_engine` callables. Tests use fakes; production uses STAC and `uv`.
- Verdict identity is the tuple of verdicts in precedence order, so `["ALIVE","PRE_EXISTING"]` and `["PRE_EXISTING","ALIVE"]` are equal.
- Banned words are scrubbed in one function (`scrub`) that every user-facing string passes through.
- Agents run the same stages through `backend/cli.py`, passing files between stages, so the crew and the backend share one implementation.
- Only one run executes at a time; a second request while one is active returns the active run id.

## Priority
GHOST (0) < CANT_TELL (1) < ALIVE (2) < PRE_EXISTING (3); ties broken by more new scenes, then id.
