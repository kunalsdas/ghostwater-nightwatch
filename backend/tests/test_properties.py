from hypothesis import given, strategies as st

from nightwatch.digest import build_digest
from nightwatch.verdicts import BANNED_WORDS, PRECEDENCE, contains_banned, diff_verdicts, scrub

verdicts = st.lists(st.sampled_from(PRECEDENCE), max_size=4)
text = st.one_of(
    st.text(max_size=40),
    st.sampled_from(BANNED_WORDS).map(str.upper),
    st.lists(st.sampled_from(BANNED_WORDS + ("x", " ")), max_size=6).map("".join),
)


@given(verdicts)
def test_diff_idempotent_on_equal(v):
    assert diff_verdicts(v, v) is None
    assert diff_verdicts(v, list(reversed(v))) is None


@given(verdicts, verdicts)
def test_diff_symmetric(a, b):
    d, r = diff_verdicts(a, b), diff_verdicts(b, a)
    assert (d is None) == (r is None)
    if d:
        assert r == {"from": d["to"], "to": d["from"]}


@given(text)
def test_scrub_removes_banned(s):
    assert not contains_banned(scrub(s))


@given(st.lists(st.fixed_dictionaries({
    "id": text, "status": st.sampled_from(["ok", "failed"]),
    "from": verdicts, "to": verdicts, "new_scenes": st.integers(0, 99),
    "evidence": st.just({}), "confidence": text,
}), max_size=6))
def test_digest_never_contains_banned_words(results):
    d = build_digest(results, "run", "t")
    assert not contains_banned(d["text"])
    assert not contains_banned(" ".join(d["lines"]) + d["headline"])


# --- Round 2 properties -------------------------------------------------------
import json  # noqa: E402
from pathlib import Path  # noqa: E402

from nightwatch import engine as eng  # noqa: E402
from nightwatch.pipeline import PATH_DIRECT, PATH_MCP, comparable_count  # noqa: E402

metres = st.one_of(st.none(), st.floats(0, 5000, allow_nan=False))
new_fields = st.fixed_dictionaries({
    "new_water_nearby": st.one_of(st.none(), st.fixed_dictionaries({
        "area_m2": st.floats(0, 1e5, allow_nan=False), "centroid_offset_m": st.floats(0, 5000, allow_nan=False),
        "first_seen": st.just("2023-05"), "before_frequency": st.just(0.1), "after_frequency": st.just(0.9)})),
    "location_agreement": st.one_of(st.none(), st.fixed_dictionaries({
        "pdf_vs_portal_m": metres, "used": st.sampled_from(["portal", "pdf"])})),
    "inspection_conducted": st.sampled_from(["Yes", "No"]),
    "success_story": st.booleans(),
    "footprint_source_detail": text,
})


def _rounded(v):
    return int(round(v))


@given(new_fields, text)
def test_digest_new_field_lines_are_clean_and_rounded(fields, name):
    r = {"id": "AS-1", "status": "ok", "name": name, "from": ["CANT_TELL"], "to": ["ALIVE"],
         "new_scenes": 2, "evidence": {}, "confidence": "high", **fields}
    d = build_digest([r], "run", "t")
    assert not contains_banned(d["text"])
    nw, la = fields["new_water_nearby"], fields["location_agreement"]
    has_nw = nw is not None
    has_la = la is not None and la["pdf_vs_portal_m"] is not None
    assert any("outline re-anchored" in x for x in d["lines"]) == has_nw
    assert any("location sources differ" in x for x in d["lines"]) == has_la
    if has_nw:
        assert f"({_rounded(nw['centroid_offset_m'])} m from the reported point)" in d["text"]
    if has_la:
        assert f"location sources differ by {_rounded(la['pdf_vs_portal_m'])} m" in d["text"]


@given(st.dictionaries(st.sampled_from(eng.SITE_EXTRA_FIELDS), st.one_of(st.none(), st.integers(), st.text(max_size=5))))
def test_read_site_passes_new_fields_or_none(present):
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        (root / "sites").mkdir()
        (root / "sites" / "A1.json").write_text(json.dumps(
            {"id": "A1", "lat": 1, "lon": 2, "verdict": ["ALIVE"], **present}))
        cfg = eng.Config(root=root, claims=root / "c.json", data=root)
        site = eng.read_site(cfg, "A1")
        for k in eng.SITE_EXTRA_FIELDS:
            assert site[k] == present.get(k)


@given(st.booleans(), st.booleans(), st.booleans())
def test_sites_dir_resolution_order(data_env, has_data, has_web):
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        root = Path(t) / "gw"
        if has_data:
            (root / "data" / "sites").mkdir(parents=True)
        if has_web:
            (root / "web" / "public" / "data" / "sites").mkdir(parents=True)
        env = {"GHOSTWATER_ROOT": str(root)}
        if data_env:
            env["GHOSTWATER_DATA"] = str(Path(t) / "custom")
        got = eng.load_config(env).sites_dir
        if data_env:
            want = (Path(t) / "custom" / "sites")
        elif has_data:
            want = root.resolve() / "data" / "sites"
        else:
            want = root.resolve() / "web" / "public" / "data" / "sites"
        assert got == want


@given(st.integers(0, 50), st.one_of(st.none(), st.sampled_from([PATH_MCP, PATH_DIRECT])),
       st.sampled_from([PATH_MCP, PATH_DIRECT]))
def test_counts_never_compared_across_paths(stored, stored_path, path):
    got = comparable_count(stored, stored_path, path)
    assert got == (stored if stored_path == path else 0)
