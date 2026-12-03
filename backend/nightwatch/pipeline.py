"""Scout -> Analyst -> Scribe stages. Fetching and engine calls are injectable."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Optional

from . import engine as eng
from . import stac
from .digest import build_digest
from .queue import build_queue
from .store import Store
from .verdicts import diff_verdicts, normalize, priority_key, scrub

FetchScenes = Callable[[Mapping[str, Any], datetime], int]
RunEngine = Callable[[str], None]
ReadSite = Callable[[str], Optional[dict[str, Any]]]


def now_iso() -> str:
    return stac.iso(datetime.now(timezone.utc))


@dataclass
class Ctx:
    store: Store
    sites: Callable[[], dict[str, dict[str, Any]]]
    read_site: ReadSite
    fetch_scenes: FetchScenes = stac.fetch_new_scenes
    run_engine: RunEngine = lambda site_id: None
    now: Callable[[], str] = now_iso


def scout_stage(ctx: Ctx, max_sites: int) -> dict[str, Any]:
    """Search STAC once per site (priority order) until `max_sites` have new scenes."""
    sites = ctx.sites()
    state_sites = ctx.store.load()["sites"]
    ordered = sorted(
        ({**s, "new_scenes": state_sites.get(s["id"], {}).get("new_scenes", 0)} for s in sites.values()),
        key=priority_key,
    )
    found: dict[str, int] = {}
    errors: dict[str, str] = {}
    scanned = 0
    quiet: list[str] = []
    for s in ordered:
        if len(found) >= max_sites:
            break
        scanned += 1
        since_txt = state_sites.get(s["id"], {}).get("last_checked") or s["result_time"]
        try:
            n = ctx.fetch_scenes(s, stac.parse_dt(since_txt))
        except Exception as exc:  # noqa: BLE001 - one bad site must not stop the scan
            errors[s["id"]] = scrub(f"{type(exc).__name__}: {exc}")[:200]
            continue
        if n > 0:
            found[s["id"]] = n
        else:
            quiet.append(s["id"])
    stamp = ctx.now()

    def apply(state: dict[str, Any]) -> None:
        for sid in quiet:
            rec = state["sites"].setdefault(sid, {})
            rec.update(last_checked=stamp, new_scenes=0, last_error=None)
            rec.setdefault("last_verdict", list(normalize(sites[sid]["verdict"])))
        for sid, n in found.items():
            state["sites"].setdefault(sid, {})["new_scenes"] = n
        for sid, msg in errors.items():
            state["sites"].setdefault(sid, {})["last_error"] = msg

    ctx.store.update(apply)
    queue = build_queue(sites.values(), found, max_sites)
    return {"created_at": stamp, "scanned": scanned, "queue": queue, "errors": errors}


def analyst_stage(ctx: Ctx, queue: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Re-run the engine for queued sites only and diff against the previous verdict."""
    results: list[dict[str, Any]] = []
    for item in queue:
        sid = item["id"]
        before = ctx.read_site(sid)
        prev = normalize(before["verdict"]) if before else ()
        try:
            ctx.run_engine(sid)
            after = ctx.read_site(sid)
            if after is None:
                raise RuntimeError("site result missing after engine run")
        except Exception as exc:  # noqa: BLE001
            results.append({"id": sid, "status": "failed", "new_scenes": item.get("new_scenes", 0),
                            "from": list(prev), "to": list(prev),
                            "error": scrub(f"{type(exc).__name__}: {exc}")[:200]})
            continue
        new = normalize(after["verdict"])
        results.append({
            "id": sid, "status": "ok", "name": scrub(after.get("name", "")),
            "new_scenes": item.get("new_scenes", 0),
            "from": list(prev), "to": list(new),
            "change": diff_verdicts(prev, new),
            "evidence": after.get("evidence", {}), "confidence": after.get("confidence", "low"),
        })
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
           "started_at": ctx.now(), "finished_at": None, "steps": [], "queue": [],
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
        _patch(ctx, run_id, queue=scouted["queue"], scout_errors=scouted["errors"])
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
    )
