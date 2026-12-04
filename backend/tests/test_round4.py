import json

from hypothesis import given, strategies as st

from nightwatch.category import (CATEGORY_ORDER, CHECK_COORDINATES_SENTENCE, category_rank, display_category)
from nightwatch.digest import build_digest
from nightwatch.verdicts import contains_banned, priority_key, verdict_sentence
from nightwatch.worldwatch import read_world_watch

EV = {"wet_seasons_after": 0, "observed_seasons_after": 4, "valid_obs_count": 52}
NOTE = "Registered point is inside a settlement"


def test_display_category_cases():
    assert display_category(["GHOST"]) == "no_water"
    assert display_category(["GHOST"], "  ") == "no_water"
    assert display_category(["GHOST"], NOTE) == "check_coordinates"
    assert display_category(["PRE_EXISTING", "GHOST"], NOTE) == "check_coordinates"
    assert display_category(["ALIVE", "GHOST"], NOTE) == "water_confirmed"
    assert display_category(["PRE_EXISTING", "ALIVE"]) == "water_confirmed"
    assert display_category(["PRE_EXISTING"], NOTE) == "water_before"
    assert display_category(["CANT_TELL"], NOTE) == "cant_tell"
    assert display_category([]) == "cant_tell"
    assert display_category(None, 5) == "cant_tell"


@given(st.lists(st.sampled_from(["GHOST", "ALIVE", "PRE_EXISTING", "CANT_TELL", "x"]), max_size=4),
       st.one_of(st.none(), st.text(max_size=10), st.integers()))
def test_display_category_is_total_and_known(v, note):
    assert display_category(v, note) in CATEGORY_ORDER


def test_check_coordinates_sentence_never_says_inspect_first():
    s = verdict_sentence(["GHOST"], EV, NOTE)
    assert s == CHECK_COORDINATES_SENTENCE and "Inspect first" not in s
    assert verdict_sentence(["GHOST"], EV) == "No water detected after construction. Inspect first."


def test_sort_order_no_water_then_coordinates_then_cant_tell():
    sites = [
        {"id": "d", "verdict": ["ALIVE"]},
        {"id": "c", "verdict": ["CANT_TELL"]},
        {"id": "b", "verdict": ["GHOST"], "location_note": NOTE},
        {"id": "a", "verdict": ["GHOST"]},
        {"id": "e", "verdict": ["PRE_EXISTING"]},
    ]
    assert [s["id"] for s in sorted(sites, key=priority_key)] == ["a", "b", "c", "d", "e"]
    assert category_rank("no_water") < category_rank("check_coordinates") < category_rank("cant_tell")


def _res(sid, **kw):
    return {"id": sid, "status": "ok", "from": ["GHOST"], "to": ["GHOST"], "new_scenes": 2,
            "evidence": EV, "confidence": "high", "inspection_conducted": "No", **kw}


def test_digest_groups_split_coordinates_from_inspect_first():
    d = build_digest([_res("A"), _res("B", location_note=NOTE)], "r", "t")
    g = {x["key"]: x for x in d["groups"]}
    assert [i["id"] for i in g["inspect_first"]["items"]] == ["A"]
    assert [i["id"] for i in g["coordinates"]["items"]] == ["B"]
    assert CHECK_COORDINATES_SENTENCE in g["coordinates"]["items"][0]["text"]
    assert "Inspect first" not in g["coordinates"]["items"][0]["text"]
    assert d["groups"].index(g["inspect_first"]) < d["groups"].index(g["coordinates"])


def test_digest_change_line_for_coordinates_site_has_no_inspect_first():
    d = build_digest([_res("B", **{"from": ["CANT_TELL"]}, location_note=NOTE)], "r", "t")
    assert "moved from CANT_TELL to GHOST" in d["lines"][0]
    assert "Inspect first" not in d["lines"][0] and not contains_banned(json.dumps(d))


def test_world_watch_reader(tmp_path):
    assert read_world_watch(tmp_path) == []
    (tmp_path / "lost-waters").mkdir()
    (tmp_path / "lost-waters" / "index.json").write_text(json.dumps([
        {"id": "WW-A", "name": "Lake A", "country": "Chile", "lost_water_verdict": "GONE",
         "yearly_water_area_km2": {"2019": 1.5, "2017": 9.256, "2026": 0.0}},
        {"id": "WW-B", "name": "A fake lake"}, "junk", {"id": 3},
    ]))
    a, b = read_world_watch(tmp_path)
    assert (a["name"], a["country"], a["verdict_label"]) == ("Lake A", "Chile", "Water gone")
    assert (a["first_year"], a["first_km2"], a["last_year"], a["last_km2"]) == (2017, 9.26, 2026, 0.0)
    assert b["name"] == "A unverified lake" and b["first_km2"] is None
    (tmp_path / "lost-waters" / "index.json").write_text("{bad")
    assert read_world_watch(tmp_path) == []
