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
