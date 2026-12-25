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


@given(scores, st.lists(st.tuples(st.sampled_from(Q), st.integers(0, sc.MAX_WEIGHT)), max_size=12))
def test_the_limit_holds_after_unmeasured_qualities_drop_out(v, moves):
    f, w = factors(v), dict(sc.STYLES["Balanced"])
    for q, x in moves:
        w = rebalance({**w, q: x}, q, sc.MAX_WEIGHT)
    score, share = sc.total(f, w)
    if np.isfinite(score):
        assert share.sum() == pytest.approx(1) and (share[f.isna()] == 0).all()
        assert share.max() <= max(sc.MAX_WEIGHT / 100, 1 / f.notna().sum()) + 1e-9


def test_a_bank_cannot_be_flattered_through_what_is_missing():
    """Before, one missing quality let 30% + 30% + 10% grow to 43% + 43% + 14%."""
    f = factors([65, 60, 100, None, 50, 65, 53])
    score, share = sc.total(f, {"Profitability": 30, "Financial strength": 30, "Value": 30, "Stability": 10})
    assert share.max() <= .30 + 1e-9 and score < 80          # 80 is what it used to give


def test_banks_have_a_measure_of_financial_strength():
    from stockapp.synthetic import fake_universe
    u = fake_universe(5)
    bank = next(t for t, c in u["company"].items() if "Bank" in c["industry"])
    m = sc.rate(u["company"][bank], u["statements"][bank], u["prices"][bank], u["market"], 1.0)
    assert np.isfinite(sc.factor_scores(m)["Financial strength"]) and "Equity cushion" in list(m["label"])


@given(scores, st.lists(st.integers(0, 30), min_size=7, max_size=7).filter(any))
def test_no_mix_calls_a_company_with_a_weak_spot_a_high_match(v, w):
    f = factors(v)
    weak = sc.weak_spots(f)
    assert set(weak) == {q for q in Q if q != "Income" and f[q] < sc.WEAK}
    score = sc.total(f, dict(zip(Q, w)))[0]
    if weak and np.isfinite(score):
        assert sc.verdict(score, weak) != "High match"


def test_an_odd_mix_needs_the_styles_to_agree():
    """Coca-Cola, December 2026: the three best qualities at 30% gave 81, while only the Low risk style called it a high match."""
    ko = factors([27, 29, 58, 63, 93, 96, 56])
    odd = {"Financial strength": 30, "Momentum": 30, "Stability": 30, "Profitability": 10}
    score, word, weak, agree = sc.judge(ko, odd)
    assert score > 80 and not weak and agree < sc.AGREE and word == "Partial match"
    low_risk = sc.judge(ko, sc.STYLES["Low risk"])
    assert agree == 1 and low_risk[1] == "High match"                                    # a ready-made style stands on its own
    assert sc.judge(factors([80] * 7), odd)[1] == "High match"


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
    three = [next(q for q in Q if q == n) for n in ("Profitability", "Momentum", "Stability")]
    next(b for b in at.button if b.label == "Balanced").click().run()                    # a style also forgets what was set by hand
    for q in three:
        next(s for s in at.slider if s.label == q).set_value(30).run()
    assert [mine()[q] for q in three] == [30, 30, 30] and sum(mine().values()) == 100
    next(b for b in at.button if b.label == "Reset the weights").click().run()
    assert mine() == sc.STYLES["Balanced"]


def test_a_kinder_scale_cannot_hide_a_weak_spot_or_win_the_styles_over():
    ours, kinder = factors([20, 51, 94, 97, 95, 65, 8]), factors([60, 51, 94, 97, 95, 65, 8])
    score, word, weak, _ = sc.judge(kinder, sc.STYLES["Balanced"], ours)
    assert score > sc.HIGH and weak == ["Value"] and word == "Partial match"
    plain = factors([30, 45, 60, 60, 60, 60, 40])
    assert sc.judge(plain + 25, sc.STYLES["Balanced"], plain)[1] == "Partial match"         # no style agrees on the standard scale
