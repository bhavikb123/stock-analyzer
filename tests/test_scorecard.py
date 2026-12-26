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


def test_every_style_adds_up_to_100_and_the_default_favours_what_paid():
    for w in sc.STYLES.values():
        assert list(w) == Q and sum(w.values()) == 100
    b = sc.STYLES["Balanced"]
    assert b["Profitability"] > b["Momentum"] > b["Growth"] and set(sc.WHY) == set(Q) and set(sc.STYLE_NOTES) == set(sc.STYLES)
    assert max(sc.STYLES["Momentum"], key=sc.STYLES["Momentum"].get) == "Momentum" and sc.STYLES["Momentum"]["Growth"] == 30


@given(scores, st.lists(st.tuples(st.sampled_from(Q), st.integers(0, 100)), max_size=12))
def test_whatever_the_user_drags_the_screen_adds_up(v, moves):
    f, w = factors(v), dict(sc.STYLES["Balanced"])
    for q, x in moves:
        w = rebalance({**w, q: x}, q)
        assert sum(w.values()) == 100 and w[q] == x
    score, share = sc.total(f, w)
    if np.isfinite(score):
        assert sum(round_100(share.to_dict()).values()) == 100
        pts = sc.points(f, share)
        assert pts["points"].sum() == pytest.approx(score, abs=.051) and pts["weight"].sum() == pytest.approx(100)
        assert (pts["points"] - pts["score"] * share[pts.index]).abs().max() < .1 + 1e-6


def test_one_quality_can_have_all_the_weight():
    f = factors([10, 10, 10, 100, 10, 10, 10])
    score, share = sc.total(f, {"Financial strength": 100})
    assert score == 100 and share["Financial strength"] == 1
    assert sc.judge(f, {"Financial strength": 100})[1] == "Partial match"           # but it still can't hide what's weak


@given(scores, st.lists(st.tuples(st.sampled_from(Q), st.integers(0, 100)), max_size=12))
def test_unmeasured_qualities_drop_out_and_the_rest_share(v, moves):
    f, w = factors(v), dict(sc.STYLES["Balanced"])
    for q, x in moves:
        w = rebalance({**w, q: x}, q)
    score, share = sc.total(f, w)
    if np.isfinite(score):
        assert share.sum() == pytest.approx(1) and (share[f.isna()] == 0).all()


def test_banks_have_a_measure_of_financial_strength():
    from stockapp.synthetic import fake_universe
    u = fake_universe(5)
    bank = next(t for t, c in u["company"].items() if "Bank" in c["industry"])
    m = sc.rate(u["company"][bank], u["statements"][bank], u["prices"][bank], u["market"], 1.0)
    assert np.isfinite(sc.factor_scores(m)["Financial strength"]) and "Equity cushion" in list(m["label"])


@given(scores, st.lists(st.integers(0, 100), min_size=7, max_size=7).filter(any))
def test_no_mix_calls_a_company_with_a_weak_spot_a_high_match(v, w):
    f = factors(v)
    weak = sc.weak_spots(f)
    assert set(weak) == {q for q in Q if q != "Income" and f[q] < sc.WEAK}
    score = sc.total(f, dict(zip(Q, w)))[0]
    if weak and np.isfinite(score):
        assert sc.verdict(score, weak, len(sc.STYLES)) != "High match"


def test_an_odd_mix_needs_the_styles_to_agree():
    f = factors([30, 30, 40, 45, 95, 90, 40])
    odd = {"Momentum": 60, "Stability": 40}
    score, word, weak, agree = sc.judge(f, odd)
    assert score > 90 and not weak and agree < sc.AGREE and word == "Partial match"
    assert sc.judge(factors([80] * 7), odd)[1] == "High match"
    assert sc.AGREE > len(sc.STYLES) / 2


def test_what_counts_as_good_comes_from_real_companies():
    """The middle company scores 50, and every sector's three numbers go steadily from bad to good."""
    assert sc.GOOD["companies"] > 450 and sc.GOOD["groups"][sc.BANKS]["n"] >= 12
    for g in sc.GOOD["groups"]:
        t = sc.default_scale(g)
        for m in sc.METRICS:
            lo, mid, hi = t.loc[m.key, sc.ENDS]
            if np.isfinite(mid):
                assert (lo < mid < hi) if m.higher else (lo > mid > hi), (g, m.key)
    company = [m for m in sc.METRICS if m.who != "bank"]
    t, k = sc.default_scale("Technology"), {m.key: 100 if m.unit == "%" else 1 for m in sc.METRICS}
    for col, want in zip(sc.ENDS, (0, 50, 100)):
        got = sc.score_metrics({m.key: t.loc[m.key, col] / k[m.key] for m in company}, False, t)
        assert got["score"].tolist() == pytest.approx([want] * len(company), abs=1e-6)


def test_the_same_margin_means_different_things_in_different_sectors():
    v = {"op_margin": .15}
    one = lambda g: sc.score_metrics(v, False, sc.default_scale(g)).set_index("key").loc["op_margin", "score"]  # noqa: E731
    assert one("Consumer Cyclical") > 50 > one("Technology")
    assert sc.group_of({"industry": "Insurance - Life", "sector": "Financial Services"}) == sc.INSURERS
    assert sc.group_of({"industry": "", "sector": "Something new"}) == sc.ALL


def test_numbers_out_of_order_are_left_out_instead_of_scored_wrongly():
    t = sc.default_scale("Technology")
    t.loc["roic", "Scores 50"] = 500
    assert np.isnan(sc.score_metrics({"roic": .2}, False, t).set_index("key").loc["roic", "score"])


def test_profit_growth_handles_losses():
    from stockapp.synthetic import fake_universe
    u = fake_universe(1)
    c, s, p = (u[k]["DEMO01"] for k in ("company", "statements", "prices"))
    s.loc["ni_common"] = [100.0, 1, 1, 172.8]
    grow = lambda: sc.measure(c, s, p, u["market"], 1.0)["profit_cagr"]  # noqa: E731
    assert grow() == pytest.approx(.2)
    s.loc["ni_common"] = [100.0, 1, 1, -5]
    m = sc.rate(c, s, p, u["market"], 1.0).set_index("key")
    assert m.loc["profit_cagr", "score"] == 0                       # a profit that became a loss is the worst, not unknown
    s.loc["ni_common"] = [-5.0, 1, 1, 100]
    assert np.isnan(grow())


def test_paying_no_dividend_is_not_a_weak_spot():
    f = factors([80, 80, 80, 80, 80, 80, 0])
    assert sc.weak_spots(f) == [] and sc.judge(f, sc.STYLES["Balanced"])[1] == "High match"


def test_the_page_keeps_100_percent_and_names_weak_spots():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/scorecard.py").run()
    mine = lambda: {x.label: x.value for x in at.slider if x.label in Q}  # noqa: E731
    assert mine() == sc.STYLES["Balanced"]
    for q, x in (("Value", 60), ("Growth", 0), ("Income", 30)):
        next(s for s in at.slider if s.label == q).set_value(x).run()
        assert not at.exception and sum(mine().values()) == 100 and mine()[q] == x
    said = " ".join(m.value for m in at.markdown)
    assert "The 7 styles give it" in said
    three = [next(q for q in Q if q == n) for n in ("Profitability", "Momentum", "Stability")]
    next(b for b in at.button if b.label == "Balanced").click().run()                    # a style also forgets what was set by hand
    for q in three:
        next(s for s in at.slider if s.label == q).set_value(30).run()
    assert [mine()[q] for q in three] == [30, 30, 30] and sum(mine().values()) == 100
    next(s for s in at.slider if s.label == "Momentum").set_value(100).run()
    assert mine()["Momentum"] == 100 and sum(mine().values()) == 100
    next(b for b in at.button if b.label == "Reset the weights").click().run()
    assert mine() == sc.STYLES["Balanced"]


def test_a_kinder_scale_cannot_hide_a_weak_spot_or_win_the_styles_over():
    ours, kinder = factors([10, 51, 94, 97, 95, 65, 8]), factors([60, 51, 94, 97, 95, 65, 8])
    score, word, weak, _ = sc.judge(kinder, sc.STYLES["Balanced"], ours)
    assert score > sc.HIGH and weak == ["Value"] and word == "Partial match"
    plain = factors([30, 45, 50, 50, 50, 50, 40])
    assert sc.judge(plain + 25, sc.STYLES["Balanced"], plain)[1] == "Partial match"         # no style agrees on the default scale


def test_the_users_own_numbers_apply_to_every_company_and_reset():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.session_state["scale_own"] = {"pe_fwd": {"Scores 100": 30.0, "Scores 50": 40.0, "Scores 0": 60.0}}
    at.run()
    at.switch_page("views/scorecard.py").run()
    assert not at.exception and "your own scale" in " ".join(x.proto.body for x in at.get("html"))
    next(b for b in at.button if b.label == "Reset to the default numbers").click().run()
    assert not at.exception and "scale_own" not in at.session_state and "your own scale" not in " ".join(x.proto.body for x in at.get("html"))


def test_canadian_banks_are_not_called_weak_for_their_accounting_rules():
    from stockapp.synthetic import fake_universe
    u = fake_universe(5)
    bank = next(t for t, c in u["company"].items() if "Bank" in c["industry"])
    m = sc.rate(u["company"][bank] | {"report_currency": "CAD"}, u["statements"][bank], u["prices"][bank], u["market"], 1.0)
    f = sc.factor_scores(m)
    assert np.isnan(f["Financial strength"]) and "Financial strength" not in sc.judge(f, sc.STYLES["Balanced"])[2]
