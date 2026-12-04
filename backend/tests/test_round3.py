import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from hypothesis import given, strategies as st

from nightwatch import checkrequests as cr
from nightwatch import engine as eng
from nightwatch import pipeline
from nightwatch.digest import build_digest
from nightwatch.report import CAP, build_groups
from nightwatch.siteview import clean_extras
from nightwatch.store import Store
from nightwatch.verdicts import contains_banned

EV = {"wet_seasons_after": 0, "observed_seasons_after": 4, "valid_obs_count": 52}


def res(sid, to=("GHOST",), frm=("GHOST",), conf="high", **kw):
    return {"id": sid, "status": "ok", "from": list(frm), "to": list(to), "new_scenes": 2,
            "evidence": EV, "confidence": conf, **kw}


def issue(sid, body=None, title=None):
    payload = {"sarovar_id": sid, "state": "Assam", "district": "Kamrup", "lat": 26.1, "lon": 91.7}
    return {"number": 1, "title": title or f"Check request: Sarovar {sid}",
            "body": body if body is not None else f"Please check.\n\n```json\n{json.dumps(payload)}\n```\n"}


# --- check requests -------------------------------------------------------------------------

def test_parse_issue_ok_and_rejections():
    assert cr.parse_issue(issue("AS-1")) == {"sarovar_id": "AS-1", "state": "Assam", "district": "Kamrup",
                                             "lat": 26.1, "lon": 91.7}
    assert cr.parse_issue(issue("AS-1", title="Something else")) is None
    assert cr.parse_issue(issue("AS-1", title="Check request: Sarovar AS-2")) is None  # id mismatch
    assert cr.parse_issue(issue("AS-1", body="no block")) is None
    assert cr.parse_issue(issue("AS-1", body="```json\n{nope\n```")) is None
    assert cr.parse_issue(issue("../x", body='```json\n{"sarovar_id": "../x"}\n```', title="Check request: Sarovar ../x")) is None


def test_normalize_scrubs_dedupes_and_bounds():
    out = cr.normalize_requests([
        {"sarovar_id": "A", "state": "fake state", "lat": 999, "lon": 10},
        {"sarovar_id": "A"}, {"sarovar_id": 5}, "x"])
    assert len(out) == 1 and not contains_banned(json.dumps(out)) and out[0]["lat"] is None and out[0]["lon"] == 10.0


def test_load_queue_missing_and_bad(tmp_path):
    assert cr.load_queue(tmp_path / "none.json") == []
    p = tmp_path / "q.json"
    p.write_text("{bad")
    assert cr.load_queue(p) == []
    p.write_text(json.dumps({"requests": [{"sarovar_id": "A"}]}))
    assert [r["sarovar_id"] for r in cr.load_queue(p)] == ["A"]


def test_refresh_is_read_only_and_writes_file(tmp_path):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout=json.dumps([issue("AS-1"), issue("AS-2", body="x")]))

    out = tmp_path / "requests" / "queue.json"
    info = cr.refresh_from_github("owner/repo", out, run=run, which=lambda n: "/bin/gh")
    assert info == {"status": "refreshed", "reason": "", "count": 1}
    assert [r["sarovar_id"] for r in json.loads(out.read_text())] == ["AS-1"]
    (cmd,) = calls
    assert cmd[:3] == ["gh", "issue", "list"] and "--repo" in cmd and "owner/repo" in cmd
    assert not {"comment", "close", "edit", "create", "api"} & set(cmd)


def test_refresh_skips_without_repo_gh_or_on_failure(tmp_path):
    out = tmp_path / "q.json"
    out.write_text('[{"sarovar_id": "KEEP"}]')
    boom = lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run"))  # noqa: E731
    assert cr.refresh_from_github(None, out, run=boom, which=lambda n: "gh")["status"] == "skipped"
    assert cr.refresh_from_github("not a slug", out, run=boom, which=lambda n: "gh")["status"] == "skipped"
    assert cr.refresh_from_github("o/r", out, run=boom, which=lambda n: None)["status"] == "skipped"
    bad = lambda *a, **k: SimpleNamespace(returncode=1, stdout="")  # noqa: E731
    assert cr.refresh_from_github("o/r", out, run=bad, which=lambda n: "gh")["status"] == "failed"
    timeout = lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("gh", 1))  # noqa: E731
    assert cr.refresh_from_github("o/r", out, run=timeout, which=lambda n: "gh")["status"] == "failed"
    assert json.loads(out.read_text()) == [{"sarovar_id": "KEEP"}]


def test_issue_url_roundtrips_through_parser():
    site = {"id": "AS-9", "state": "Assam", "district": "Nagaon", "lat": 26.2, "lon": 92.9}
    url = cr.issue_url("owner/repo", site)
    q = parse_qs(urlparse(url).query)
    assert urlparse(url).path == "/owner/repo/issues/new"
    assert q["title"] == ["Check request: Sarovar AS-9"] and q["labels"] == ["check-request"]
    assert cr.parse_issue({"title": q["title"][0], "body": q["body"][0]}) == {
        "sarovar_id": "AS-9", "state": "Assam", "district": "Nagaon", "lat": 26.2, "lon": 92.9}
    assert cr.issue_url(None, site) is None and cr.issue_url("bad", site) is None


def _site(sid, verdict=("GHOST",)):
    return {"id": sid, "name": "P", "district": "D", "lat": 26.0, "lon": 91.0, "verdict": list(verdict),
            "confidence": "high", "evidence": EV, "result_time": "2025-01-01T00:00:00Z"}


def test_scout_searches_requested_sites_first_and_reports_unmatched(tmp_path):
    db = {s: _site(s, ("GHOST",) if s != "Z" else ("PRE_EXISTING",)) for s in "ABZ"}
    searched = []

    def fetch(s, since):
        searched.append(s["id"])
        return 1

    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=db.get, fetch_scenes=fetch,
                       requests=lambda: [{"sarovar_id": "Z"}, {"sarovar_id": "NOPE"}])
    out = pipeline.scout_stage(ctx, 2)
    assert searched[0] == "Z"
    assert [q["id"] for q in out["queue"]] == ["A", "Z"] and out["queue"][1]["requested"] is True
    assert "requested" not in out["queue"][0]
    assert out["requests"] == {"matched": ["Z"], "unmatched": ["NOPE"]}
    assert pipeline.scout_plan(ctx, 1)[0]["id"] == "Z"


# --- night report ---------------------------------------------------------------------------

def test_groups_membership_and_order():
    rows = [
        res("A", to=("ALIVE",), frm=("CANT_TELL",), conf="medium"),
        res("B", inspection_conducted="No"),
        res("C", inspection_conducted="Yes"),
        res("D", inspection_conducted="No", conf="medium"),
        res("E", to=("GHOST",), frm=("GHOST",), conf="low", location_note="Point may be off by 2 km"),
        res("H", to=("CANT_TELL",), frm=("CANT_TELL",), conf="low", location_note="Point may be off by 2 km"),
        res("F", conf="high", from_confidence="medium"),
        res("G", inspection_conducted="No", kind="control"),
    ]
    g = {x["key"]: [i["id"] for i in x["items"]] for x in build_groups(rows, lambda r: f"{r['id']} moved", lambda r: [])}
    assert g["changed"] == ["F", "A"]  # GHOST before ALIVE
    assert g["inspect_first"] == ["B"]
    assert g["coordinates"] == ["E"]
    assert g["could_not_judge"] == ["H"]
    assert build_groups([], lambda r: "", lambda r: []) == []


def test_groups_are_capped_with_more_line():
    rows = [res(f"S{i:02d}", inspection_conducted="No") for i in range(CAP + 3)]
    d = build_digest(rows, "r", "t")
    g = next(x for x in d["groups"] if x["key"] == "inspect_first")
    assert len(g["items"]) == CAP and g["more"] == "+3 more" and g["total"] == CAP + 3
    assert "+3 more" in d["lines"] and "Inspect first (8 sites):" in d["text"]


def test_digest_confidence_change_counts_as_changed_and_text_is_neutral():
    r = res("AS-1", frm=("GHOST",), to=("GHOST",), conf="high", from_confidence="low",
            location_note="Registered point is 3 km from the pond fake outline", inspection_conducted="No")
    d = build_digest([r], "r", "t")
    assert d["groups"][0]["key"] == "changed" and "confidence moved from low to high" in d["groups"][0]["items"][0]["text"]
    assert not contains_banned(json.dumps(d))
    assert "Coordinates need checking (1 site):" in d["text"] and "Inspect first (" not in d["text"]
    assert "Unchanged after new images" not in d["text"]


@given(st.text(max_size=30), st.text(max_size=30))
def test_digest_groups_never_contain_banned_words(note, name):
    r = res("A1", name=name, location_note=note, inspection_conducted="No")
    assert not contains_banned(json.dumps(build_digest([r], "r", "t")))


def test_analyst_records_confidence_change(tmp_path):
    db = {"A": {**_site("A"), "confidence": "low"}}

    def engine(sid):
        db[sid] = {**_site(sid), "confidence": "high"}

    ctx = pipeline.Ctx(store=Store(tmp_path / "s.json"), sites=lambda: db, read_site=db.get, run_engine=engine)
    (r,) = pipeline.analyst_stage(ctx, [{"id": "A", "new_scenes": 1}])
    assert r["from_confidence"] == "low" and r["confidence"] == "high" and r["changed"] is True and r["change"] is None


# --- tolerant site reading --------------------------------------------------------------------

def test_clean_extras_tolerates_garbage_and_missing():
    empty = clean_extras({})
    assert empty["new_water_nearby"] is None and empty["inspection_conducted"] is None and empty["evidence"] == {}
    junk = clean_extras({"kind": 5, "state": 3, "new_water_nearby": "x", "evidence": [], "location_note": ["a"],
                         "inspection_conducted": "maybe", "location_agreement": 4, "success_story": "yes"})
    assert all(v in (None, {}) for v in junk.values())


def test_clean_extras_full_record():
    out = clean_extras({
        "kind": "lost_water", "state": "Assam", "inspection_conducted": "No",
        "location_note": "Point is a scam of 2 km", "footprint_source_detail": "OSM",
        "new_water_nearby": {"area_m2": 900.5, "centroid_offset_m": 212.0, "first_seen": "2023-06"},
        "evidence": {"observed_seasons_after": 4, "wet_seasons_after": 0, "wet_seasons_before": 1,
                     "valid_obs_count": 52, "sar_filled_seasons": 2, "other": 1}})
    assert out["kind"] == "lost_water" and out["new_water_nearby"]["centroid_offset_m"] == 212.0
    assert out["evidence"] == {"observed_seasons_after": 4, "wet_seasons_after": 0, "wet_seasons_before": 1,
                               "valid_obs_count": 52, "sar_filled_seasons": 2}
    assert not contains_banned(json.dumps(out))


def test_read_site_tolerates_odd_files(tmp_path):
    (tmp_path / "sites").mkdir()
    cfg = eng.Config(root=tmp_path, claims=tmp_path / "c.json", data=tmp_path)
    (tmp_path / "sites" / "A.json").write_text(json.dumps(
        {"id": "A", "lat": 1, "lon": 2, "verdict": "GHOST", "confidence": None, "evidence": "x",
         "thumb": "thumbs/a.webp", "frames": ["f/1.jpeg", "f/2.avif"], "kind": "control"}))
    s = eng.read_site(cfg, "A")
    assert s["verdict"] == ["GHOST"] and s["confidence"] == "low" and s["evidence"] == {} and s["thumb"] == "thumbs/a.webp"
    for ext in ("png", "webp", "jpg", "avif", "gif"):
        (tmp_path / f"t.{ext}").write_bytes(b"x")
        assert eng.resolve_media(cfg, f"t.{ext}") is not None
    assert eng.resolve_media(cfg, "../etc/passwd") is None and eng.resolve_media(cfg, "t.txt") is None
