import json

from nightwatch import pipeline
from nightwatch.store import Store


def site(sid, verdict):
    return {"id": sid, "name": "Pond", "district": "D", "lat": 26.0, "lon": 91.0, "verdict": verdict,
            "confidence": "high",
            "evidence": {"wet_seasons_after": 1, "observed_seasons_after": 2, "valid_obs_count": 9},
            "result_time": "2025-01-01T00:00:00Z"}


def test_full_run(tmp_path):
    db = {"A": site("A", ["CANT_TELL"]), "B": site("B", ["ALIVE"]), "C": site("C", ["GHOST"])}
    calls = []

    def run_engine(sid):
        calls.append(sid)
        if sid == "C":
            raise RuntimeError("boom")
        db[sid] = site(sid, ["ALIVE"])

    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: dict(db), read_site=db.get,
                       fetch_scenes=lambda s, since: {"A": 4, "C": 1}.get(s["id"], 0),
                       run_engine=run_engine, now=lambda: "2025-06-01T00:00:00Z")
    run = pipeline.new_run(ctx, 5)
    pipeline.execute_run(ctx, run["id"], 5)
    state = ctx.store.load()
    r = state["runs"][run["id"]]
    assert r["status"] == "done"
    assert sorted(calls) == ["A", "C"]  # B had no new scenes, so it was not re-run
    assert state["changes"][0]["from"] == ["CANT_TELL"] and state["changes"][0]["to"] == ["ALIVE"]
    assert state["sites"]["C"]["last_error"].startswith("RuntimeError")
    assert state["sites"]["B"]["last_checked"] == "2025-06-01T00:00:00Z"
    assert "A moved from CANT_TELL to ALIVE after 4 new clear images." in r["digest"]["text"]
    json.dumps(state)


def test_scout_error_is_isolated(tmp_path):
    db = {"A": site("A", ["GHOST"]), "B": site("B", ["GHOST"])}

    def fetch(s, since):
        if s["id"] == "A":
            raise OSError("down")
        return 2

    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=db.get,
                       fetch_scenes=fetch)
    out = pipeline.scout_stage(ctx, 5)
    assert [q["id"] for q in out["queue"]] == ["B"] and "A" in out["errors"]


def test_mcp_path_fallback_and_recording(tmp_path):
    db = {"A": site("A", ["GHOST"]), "B": site("B", ["GHOST"]), "C": site("C", ["GHOST"])}

    def mcp(s, since):
        if s["id"] == "A":
            return 3
        if s["id"] == "B":
            raise OSError("mcp down")
        return None  # error payload

    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=db.get,
                       fetch_scenes=lambda s, since: 1, mcp_search=mcp)
    out = pipeline.scout_stage(ctx, 5)
    assert out["site_paths"] == {"A": "mcp", "B": "direct", "C": "direct"}
    assert out["path"] == "direct"
    st = ctx.store.load()["sites"]
    assert st["A"]["count_path"] == "mcp" and st["B"]["count_path"] == "direct"


def test_run_records_path(tmp_path):
    db = {"A": site("A", ["GHOST"])}
    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=db.get,
                       fetch_scenes=lambda s, since: 0, mcp_search=lambda s, since: 0)
    run = pipeline.new_run(ctx, 5)
    pipeline.execute_run(ctx, run["id"], 5)
    assert ctx.store.load()["runs"][run["id"]]["path"] == "mcp"


def test_analyst_before_from_mcp_after_only_post_engine(tmp_path):
    db = {"A": site("A", ["CANT_TELL"])}
    order = []

    def engine(sid):
        order.append("engine")
        db[sid] = {**site(sid, ["GHOST"]), "new_water_nearby": {"centroid_offset_m": 42.4},
                   "location_agreement": {"pdf_vs_portal_m": 120.0, "used": "portal"}}

    def read(sid):
        order.append("read")
        return db.get(sid)

    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=read,
                       run_engine=engine, mcp_verdict=lambda sid: ["ALIVE"])
    res = pipeline.analyst_stage(ctx, [{"id": "A", "new_scenes": 2}])
    assert res[0]["from"] == ["ALIVE"] and res[0]["before_source"] == "mcp"
    assert order.index("engine") < len(order) - 1 and order[-1] == "read"  # after-read follows engine
    text = pipeline.scribe_stage(ctx, res, "r")["text"]
    assert "outline re-anchored to water that appeared after construction (42 m from the reported point)" in text
    assert "location sources differ by 120 m" in text


def test_analyst_mcp_error_uses_file(tmp_path):
    db = {"A": site("A", ["CANT_TELL"])}
    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=db.get,
                       run_engine=lambda sid: None, mcp_verdict=lambda sid: None)
    assert pipeline.analyst_stage(ctx, [{"id": "A", "new_scenes": 1}])[0]["before_source"] == "file"
