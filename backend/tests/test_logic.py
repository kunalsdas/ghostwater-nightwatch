from datetime import datetime, timezone

from nightwatch import stac
from nightwatch.digest import NO_NEWS, build_digest
from nightwatch.queue import build_queue
from nightwatch.verdicts import (contains_banned, diff_verdicts, evidence_line, normalize,
                                 priority_key, scrub, verdict_sentence)

EV = {"wet_seasons_after": 2, "observed_seasons_after": 3, "valid_obs_count": 14}


def test_normalize_order_independent():
    assert normalize(["ALIVE", "PRE_EXISTING"]) == normalize(["PRE_EXISTING", "ALIVE"])


def test_diff_basic():
    assert diff_verdicts(["CANT_TELL"], ["ALIVE"]) == {"from": ["CANT_TELL"], "to": ["ALIVE"]}
    assert diff_verdicts(["ALIVE", "PRE_EXISTING"], ["PRE_EXISTING", "ALIVE"]) is None


def test_exact_wording():
    assert verdict_sentence(["GHOST"], {}) == "No water detected after construction. Inspect first."
    assert verdict_sentence(["CANT_TELL"], {}) == "Too few clear images; can't judge."
    assert verdict_sentence(["ALIVE"], EV) == "Water confirmed in 2 seasons after construction."
    assert verdict_sentence(["PRE_EXISTING"], {}).startswith("Water body existed before 2022;")


def test_evidence_line():
    ev = {"wet_seasons_after": 0, "observed_seasons_after": 4, "valid_obs_count": 52}
    assert evidence_line(ev, "high") == "0 wet / 4 observed seasons · 52 clear images · confidence: high"


def test_scrub():
    assert scrub("A Fraudulent SCAM") == "A unverifiedulent unverified"
    assert not contains_banned(scrub("scandal fake theft cheat corrupt"))


def test_priority_order():
    sites = [
        {"id": "b", "verdict": ["ALIVE"]}, {"id": "a", "verdict": ["GHOST"]},
        {"id": "c", "verdict": ["CANT_TELL"]}, {"id": "d", "verdict": ["PRE_EXISTING"]},
    ]
    assert [s["id"] for s in sorted(sites, key=priority_key)] == ["a", "c", "b", "d"]


def test_queue_filters_sorts_caps():
    sites = [{"id": "x", "verdict": ["ALIVE"]}, {"id": "y", "verdict": ["GHOST"]},
             {"id": "z", "verdict": ["GHOST"]}]
    q = build_queue(sites, {"x": 2, "y": 1}, 1)
    assert [i["id"] for i in q] == ["y"]
    assert build_queue(sites, {}, 5) == []


def test_digest_change_wording():
    r = {"id": "AS-1", "status": "ok", "from": ["CANT_TELL"], "to": ["ALIVE"], "new_scenes": 4,
         "evidence": EV, "confidence": "medium"}
    same = {"id": "AS-2", "status": "ok", "from": ["GHOST"], "to": ["GHOST"], "new_scenes": 1}
    bad = {"id": "AS-3", "status": "failed", "new_scenes": 1, "from": [], "to": []}
    d = build_digest([r, same, bad], "r1", "t")
    assert d["headline"] == "2 sites re-checked; 1 verdict moved."
    assert "AS-1 moved from CANT_TELL to ALIVE after 4 new clear images." in d["text"]
    assert "2 wet / 3 observed seasons · 14 clear images · confidence: medium" in d["text"]
    assert "AS-2" in d["text"] and "AS-3" in d["text"]


def test_digest_empty():
    assert build_digest([], "r", "t")["headline"] == NO_NEWS


def test_stac_count_and_body():
    since = datetime(2025, 1, 1, tzinfo=timezone.utc)
    items = [{"id": "a", "datetime": "2025-02-01T00:00:00Z", "cloud_cover": 10},
             {"id": "b", "datetime": "2025-02-02T00:00:00Z", "cloud_cover": 90},
             {"id": "c", "datetime": "2024-12-01T00:00:00Z", "cloud_cover": 1},
             {"id": "a", "datetime": "2025-02-01T00:00:00Z", "cloud_cover": 10}]
    assert stac.count_new(items, since) == 1
    body = stac.search_body(26.5, 91.4, since)
    assert body["collections"] == ["sentinel-2-l2a"]
    assert body["query"] == {"eo:cloud_cover": {"lt": 70}}


def test_mcp_payload_parsing():
    from datetime import datetime, timezone
    from nightwatch import stac
    since = datetime(2025, 1, 1, tzinfo=timezone.utc)
    ok = {"data": {"scenes": [{"item_id": "a", "date": "2025-02-01", "cloud_cover": 10},
                              {"item_id": "b", "date": "2024-02-01", "cloud_cover": 10}]}}
    assert stac.count_from_mcp(ok, since) == 1
    assert stac.count_from_mcp({"error": "x"}, since) is None
    assert stac.count_from_mcp(None, since) is None
    assert stac.verdicts_from_mcp({"data": {"verdicts": ["GHOST"]}}) == ["GHOST"]
    assert stac.verdicts_from_mcp({"error": "x"}) is None


def test_resolve_media_stays_inside_data_dir(tmp_path):
    import nightwatch.engine as eng
    data = tmp_path / "data"
    (data / "thumbs").mkdir(parents=True)
    (data / "thumbs" / "a.png").write_bytes(b"x")
    (tmp_path / "secret.png").write_bytes(b"x")
    cfg = eng.Config(root=tmp_path, claims=tmp_path / "c.json", data=data)
    assert eng.resolve_media(cfg, "thumbs/a.png") == (data / "thumbs" / "a.png").resolve()
    assert eng.resolve_media(cfg, "data/thumbs/a.png") is not None
    assert eng.resolve_media(cfg, "../secret.png") is None
    assert eng.resolve_media(cfg, "thumbs/missing.png") is None
    assert eng.resolve_media(cfg, "") is None
