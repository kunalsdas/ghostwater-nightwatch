"""Scout -> Analyst -> Scribe stages. Fetching and engine calls are injectable."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Optional

from . import engine as eng
from . import checkrequests
from . import stac
from .digest import build_digest
from .queue import build_queue
from .report import is_changed
from .store import Store
from .verdicts import diff_verdicts, normalize, priority_key, scrub

FetchScenes = Callable[[Mapping[str, Any], datetime], int]
RunEngine = Callable[[str], None]
ReadSite = Callable[[str], Optional[dict[str, Any]]]


def now_iso() -> str:
    return stac.iso(datetime.now(timezone.utc))


# Path that supplied a scene count. Counts from different paths are never compared.
PATH_MCP = "mcp"
PATH_DIRECT = "direct"

McpSearch = Callable[[Mapping[str, Any], datetime], Optional[int]]
McpVerdict = Callable[[str], Optional[list[str]]]


def comparable_count(stored: Any, stored_path: Optional[str], path: str) -> int:
    """Stored new-scene count, usable only when it came from the same path (else a new baseline: 0)."""
    return int(stored or 0) if stored_path == path else 0


def run_path(paths: Mapping[str, str]) -> Optional[str]:
    """The path that answered most sites in a run (ties go to direct); None if none answered."""
    if not paths:
        return None
    mcp = sum(1 for p in paths.values() if p == PATH_MCP)
    return PATH_MCP if mcp > len(paths) - mcp else PATH_DIRECT


@dataclass
class Ctx:
    store: Store
    sites: Callable[[], dict[str, dict[str, Any]]]
    read_site: ReadSite
    fetch_scenes: FetchScenes = stac.fetch_new_scenes
    run_engine: RunEngine = lambda site_id: None
    now: Callable[[], str] = now_iso
    mcp_search: Optional[McpSearch] = None    # search_scenes via STAC_MCP; None when unavailable
    mcp_verdict: Optional[McpVerdict] = None  # site_verdict via STAC_MCP; None when unavailable
    requests: Callable[[], list[dict[str, Any]]] = lambda: []  # local check-request queue


def scout_plan(ctx: Ctx, limit: int) -> list[dict[str, Any]]:
    """Sites to search (priority order) with the start date each search should use."""
    sites = ctx.sites()
    state_sites = ctx.store.load()["sites"]
    asked = {r["sarovar_id"] for r in ctx.requests()}
    ordered = sorted(({**s, "new_scenes": state_sites.get(s["id"], {}).get("new_scenes", 0)}
                      for s in sites.values()), key=lambda s: (s["id"] not in asked, priority_key(s)))
    return [{"id": s["id"], "lat": s["lat"], "lon": s["lon"],
             "start": stac.iso(stac.parse_dt(state_sites.get(s["id"], {}).get("last_checked")
                                             or s["result_time"]))[:10]}
            for s in ordered[: max(0, limit)]]


def scout_stage(ctx: Ctx, max_sites: int) -> dict[str, Any]:
    """Search STAC once per site (priority order) until `max_sites` have new scenes."""
    sites = ctx.sites()
    state_sites = ctx.store.load()["sites"]
    preferred = PATH_MCP if ctx.mcp_search else PATH_DIRECT
    requests = ctx.requests()
    asked = {r["sarovar_id"] for r in requests}
    ordered = sorted(
        ({**s, "new_scenes": comparable_count(
            state_sites.get(s["id"], {}).get("new_scenes"),
            state_sites.get(s["id"], {}).get("count_path"), preferred)} for s in sites.values()),
        key=lambda s: (s["id"] not in asked, priority_key(s)),  # requested sites are searched first
    )
    found: dict[str, int] = {}
    paths: dict[str, str] = {}
    errors: dict[str, str] = {}
    scanned = 0
    quiet: list[str] = []
    for s in ordered:
        if len(found) >= max_sites:
            break
        scanned += 1
        since_txt = state_sites.get(s["id"], {}).get("last_checked") or s["result_time"]
        since = stac.parse_dt(since_txt)
        n: Optional[int] = None
        if ctx.mcp_search:
            try:
                n = ctx.mcp_search(s, since)
            except Exception:  # noqa: BLE001 - MCP trouble means: use the direct path
                n = None
            if n is not None:
                paths[s["id"]] = PATH_MCP
        if n is None:
            try:
                n = ctx.fetch_scenes(s, since)
            except Exception as exc:  # noqa: BLE001 - one bad site must not stop the scan
                errors[s["id"]] = scrub(f"{type(exc).__name__}: {exc}")[:200]
                continue
            paths[s["id"]] = PATH_DIRECT
        if n > 0:
            found[s["id"]] = n
        else:
            quiet.append(s["id"])
    stamp = ctx.now()

    def apply(state: dict[str, Any]) -> None:
        for sid in quiet:
            rec = state["sites"].setdefault(sid, {})
            rec.update(last_checked=stamp, new_scenes=0, last_error=None, count_path=paths[sid])
            rec.setdefault("last_verdict", list(normalize(sites[sid]["verdict"])))
        for sid, n in found.items():
            rec = state["sites"].setdefault(sid, {})
            rec["new_scenes"] = n
            rec["count_path"] = paths[sid]
        for sid, msg in errors.items():
            state["sites"].setdefault(sid, {})["last_error"] = msg

    ctx.store.update(apply)
    queue = build_queue(sites.values(), found, max_sites)
    for q in queue:
        if q["id"] in asked:
            q["requested"] = True
    return {"created_at": stamp, "scanned": scanned, "queue": queue, "errors": errors,
            "path": run_path(paths), "site_paths": paths,
            "requests": {"matched": sorted(asked & set(sites)),
                         "unmatched": sorted(asked - set(sites))}}


def analyst_stage(ctx: Ctx, queue: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Re-run the engine for queued sites only and diff against the previous verdict."""
    results: list[dict[str, Any]] = []
    for item in queue:
        sid = item["id"]
        before = ctx.read_site(sid)
        prev = normalize(before["verdict"]) if before else ()
        before_source = "file"
        prev_conf = before.get("confidence") if before else None
        if ctx.mcp_verdict:
            try:
                mv = ctx.mcp_verdict(sid)
            except Exception:  # noqa: BLE001 - fall back to the site result file
                mv = None
            if mv is not None:
                prev, before_source = normalize(mv), "mcp"
        try:
            ctx.run_engine(sid)
            after = ctx.read_site(sid)
            if after is None:
                raise RuntimeError("site result missing after engine run")
        except Exception as exc:  # noqa: BLE001
            results.append({"id": sid, "status": "failed", "new_scenes": item.get("new_scenes", 0),
                            "from": list(prev), "to": list(prev), "before_source": before_source,
                            "error": scrub(f"{type(exc).__name__}: {exc}")[:200]})
            continue
        new = normalize(after["verdict"])
        results.append({
            "id": sid, "status": "ok", "name": scrub(after.get("name", "")),
            "new_scenes": item.get("new_scenes", 0),
            "from": list(prev), "to": list(new),
            "change": diff_verdicts(prev, new),
            "evidence": after.get("evidence", {}), "confidence": after.get("confidence", "low"),
            "before_source": before_source, "after_source": "file",
            "from_confidence": prev_conf,
            **{k: after.get(k) for k in eng.SITE_EXTRA_FIELDS},
        })
        results[-1]["changed"] = is_changed(results[-1])
    stamp = ctx.now()

    def apply(state: dict[str, Any]) -> None:
        for r in results:
            rec = state["sites"].setdefault(r["id"], {})
            if r["status"] == "ok":
                rec.update(last_checked=stamp, last_verdict=r["to"],
                           new_scenes=r["new_scenes"], last_error=None)
                if r["change"]:
                    state["changes"].append({
                        "site_id": r["id"], "name": r.get("name", ""), "at": stamp,
                        "from": r["from"], "to": r["to"], "new_scenes": r["new_scenes"],
                    })
            else:
                rec["last_error"] = r["error"]

    ctx.store.update(apply)
    return results


def scribe_stage(ctx: Ctx, results: list[Mapping[str, Any]], run_id: str, scanned: int = 0) -> dict[str, Any]:
    digest = build_digest(results, run_id, ctx.now(), scanned)
    ctx.store.update(lambda st: st["digests"].append(digest))
    return digest


def new_run(ctx: Ctx, max_sites: int) -> dict[str, Any]:
    run = {"id": uuid.uuid4().hex[:12], "status": "queued", "max_sites": max_sites,
           "started_at": ctx.now(), "finished_at": None, "path": None, "steps": [], "queue": [],
           "results": [], "digest": None, "error": None}
    ctx.store.update(lambda st: st["runs"].__setitem__(run["id"], run))
    return run


def _patch(ctx: Ctx, run_id: str, **fields: Any) -> None:
    ctx.store.update(lambda st: st["runs"][run_id].update(fields))


def _step(ctx: Ctx, run_id: str, name: str, status: str) -> None:
    def apply(st: dict[str, Any]) -> None:
        steps = st["runs"][run_id]["steps"]
        for s in steps:
            if s["name"] == name:
                s["status"] = status
                return
        steps.append({"name": name, "status": status})
    ctx.store.update(apply)


def execute_run(ctx: Ctx, run_id: str, max_sites: int) -> None:
    """Run Scout -> Analyst -> Scribe, recording progress on the run record."""
    try:
        _patch(ctx, run_id, status="running")
        _step(ctx, run_id, "scout", "running")
        scouted = scout_stage(ctx, max_sites)
        _step(ctx, run_id, "scout", "done")
        _patch(ctx, run_id, queue=scouted["queue"], scout_errors=scouted["errors"],
               path=scouted["path"], site_paths=scouted["site_paths"], requests=scouted["requests"])
        _step(ctx, run_id, "analyst", "running")
        results = analyst_stage(ctx, scouted["queue"])
        _step(ctx, run_id, "analyst", "done")
        _patch(ctx, run_id, results=results)
        _step(ctx, run_id, "scribe", "running")
        digest = scribe_stage(ctx, results, run_id, scouted["scanned"])
        _step(ctx, run_id, "scribe", "done")
        _patch(ctx, run_id, status="done", digest=digest, finished_at=ctx.now())
    except Exception as exc:  # noqa: BLE001
        _patch(ctx, run_id, status="failed", finished_at=ctx.now(),
               error=scrub(f"{type(exc).__name__}: {exc}")[:300])


def make_ctx(cfg: eng.Config, store: Store) -> Ctx:
    return Ctx(
        store=store,
        sites=lambda: eng.list_sites(cfg),
        read_site=lambda sid: eng.read_site(cfg, sid),
        run_engine=lambda sid: eng.run_engine(cfg, sid),
        requests=lambda: checkrequests.load_queue(eng.requests_path()),
    )
