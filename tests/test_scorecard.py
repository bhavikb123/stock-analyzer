"""The scorecard's weights always add up to 100%, and no mix of them can hide a serious weakness."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from stockapp import scorecard as sc
from stockapp.weights import rebalance, round_100

Q = list(sc.FACTORS)
scores = st.lists(st.one_of(st.none(), st.floats(0, 100)), min_size=7, max_size=7).filter(lambda v: any(x is not None for x in v))


def factors(v) -> pd.Series:
    return pd.Series(v, index=Q, dtype=float)


def test_every_style_adds_up_to_100_and_respects_the_limit():
    for w in sc.STYLES.values():
        assert list(w) == Q and sum(w.values()) == 100 and max(w.values()) <= sc.MAX_WEIGHT


@given(scores, st.lists(st.tuples(st.sampled_from(Q), st.integers(0, sc.MAX_WEIGHT)), max_size=12))
def test_whatever_the_user_drags_the_screen_adds_up(v, moves):
    f, w = factors(v), dict(sc.STYLES["Balanced"])
    for q, x in moves:
        w = rebalance({**w, q: x}, q, sc.MAX_WEIGHT)
        assert sum(w.values()) == 100 and max(w.values()) <= sc.MAX_WEIGHT
    score, share = sc.total(f, w)
    if np.isfinite(score):
        assert sum(round_100(share.to_dict()).values()) == 100
        pts = sc.points(f, share)
        assert pts["points"].sum() == pytest.approx(score, abs=.051) and pts["weight"].sum() == pytest.approx(100)
        assert (pts["points"] - pts["score"] * share[pts.index]).abs().max() < .1 + 1e-6


def test_one_or_two_great_qualities_cannot_carry_a_company():
    """The most flattering mixes possible for a company that is poor at everything else."""
    f = factors([10, 10, 10, 100, 10, 10, 10])
    assert sc.total(f, {"Financial strength": 30, "Value": 30, "Growth": 30, "Income": 10})[0] == pytest.approx(37)
    f = factors([10, 100, 10, 100, 10, 10, 10])
    assert sc.total(f, {"Financial strength": 30, "Growth": 30, "Value": 30, "Income": 10})[0] < 65


@given(scores, st.lists(st.integers(0, 30), min_size=7, max_size=7).filter(any))
def test_no_mix_calls_a_company_with_a_weak_spot_a_high_match(v, w):
    f = factors(v)
    weak = sc.weak_spots(f)
    assert set(weak) == {q for q in Q if q != "Income" and f[q] < sc.WEAK}
    score = sc.total(f, dict(zip(Q, w)))[0]
    if weak and np.isfinite(score):
        assert sc.verdict(score, weak) != "High match"


def test_paying_no_dividend_is_not_a_weak_spot():
    f = factors([80, 80, 80, 80, 80, 80, 0])
    assert sc.weak_spots(f) == [] and sc.verdict(sc.total(f, sc.STYLES["Balanced"])[0], []) == "High match"


def test_the_page_keeps_100_percent_and_names_weak_spots():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/scorecard.py").run()
    mine = lambda: {x.label: x.value for x in at.slider if x.label in Q}  # noqa: E731
    assert mine() == sc.STYLES["Balanced"]
    for q, x in (("Value", 30), ("Growth", 0), ("Income", 30)):
        next(s for s in at.slider if s.label == q).set_value(x).run()
        assert not at.exception and sum(mine().values()) == 100 and mine()[q] == x and max(mine().values()) <= sc.MAX_WEIGHT
    said = " ".join(m.value for m in at.markdown)
    assert "Other investors would give it" in said
