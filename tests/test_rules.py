"""Rules that must hold for any input, not just the examples someone thought of. Hypothesis tries
hundreds of combinations and reports the simplest one that breaks a rule."""
import json
import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from stockapp import backtest as bt
from stockapp import baserates, dcf, peers, practice, report, scorecard
from stockapp.synthetic import fake_universe


@pytest.fixture(scope="module")
def u():
    return fake_universe(8, seed=3)


@pytest.fixture(scope="module")
def tests(u):
    return bt.backtest(u["prices"], u["market"], 21, 1260, u["earnings"], u["rates"], n_sims=300)


companies = st.builds(
    dcf.DCFInputs, revenue=st.floats(1e8, 5e11), growth=st.floats(-.05, .25), margin_now=st.floats(.05, .5), margin_target=st.floats(.05, .5),
    wacc=st.floats(.06, .15), terminal_growth=st.floats(0, .03), tax=st.floats(.1, .3), sales_to_capital=st.floats(1.5, 5),
    terminal_roic=st.floats(.1, .4), debt=st.just(0.0), cash=st.floats(0, 1e10), minority=st.just(0.0), shares=st.floats(1e8, 1e10))


# ---- valuation

@settings(max_examples=150, deadline=None)
@given(companies)
def test_reverse_dcf_undoes_the_dcf(i):
    """Turn a price into the growth it assumes, put that growth back in, and the price must return."""
    price = dcf.value(i)["per_share"]
    g = dcf.implied_growth(i, price)
    if g is not None:                      # None means no growth rate in the search range fits
        assert dcf.value(replace(i, growth=g))["per_share"] == pytest.approx(price, rel=1e-6)


@settings(max_examples=150, deadline=None)
@given(companies, st.floats(1.01, 5))
def test_value_scales_with_company_and_currency(i, k):
    v = dcf.value(i)["per_share"]
    bigger = replace(i, revenue=i.revenue * k, cash=i.cash * k)
    assert dcf.value(bigger)["per_share"] == pytest.approx(v * k, rel=1e-9, abs=1e-9)
    assert dcf.value(replace(i, fx=k))["per_share"] == pytest.approx(v * k, rel=1e-9, abs=1e-9)


@settings(max_examples=150, deadline=None)
@given(companies, st.floats(.005, .05))
def test_a_higher_discount_rate_never_adds_value_when_every_year_makes_cash(i, extra):
    if (dcf.project(i)["Free cash flow"] > 0).all():
        assert dcf.value(replace(i, wacc=i.wacc + extra))["per_share"] <= dcf.value(i)["per_share"]


prices = st.floats(1, 1e4)


@given(st.dictionaries(st.sampled_from("abcd"), prices, min_size=1), st.lists(st.integers(0, 10), min_size=4, max_size=4), st.integers(2, 9))
def test_blend_stays_between_the_methods_and_ignores_the_size_of_weights(vals, w, k):
    w = dict(zip("abcd", w))
    fair, share = peers.blend(vals, w)
    if sum(w[m] for m in vals) == 0:
        assert math.isnan(fair)
        return
    used = [v for m, v in vals.items() if w[m]]
    assert min(used) * (1 - 1e-9) <= fair <= max(used) * (1 + 1e-9)
    assert sum(share.values()) == pytest.approx(1)
    assert peers.blend(vals, {m: x * k for m, x in w.items()})[0] == pytest.approx(fair)


@given(st.lists(st.floats(0, 100), min_size=7, max_size=7), st.lists(st.integers(0, 10), min_size=7, max_size=7).filter(any), st.integers(2, 9))
def test_scorecard_total_is_a_true_average(scores, w, k):
    f = pd.Series(scores, index=list(scorecard.FACTORS))
    w = dict(zip(f.index, w))
    t = scorecard.total(f, w)[0]
    assert f.min() - 1e-9 <= t <= f.max() + 1e-9
    assert scorecard.total(f, {n: x * k for n, x in w.items()})[0] == pytest.approx(t)


# ---- base rates

@pytest.mark.parametrize("g", baserates.GROUPS)
def test_base_rate_tables_add_up(g):
    assert len(g[3]) == len(baserates.EDGES) + 1 and sum(g[3]) == pytest.approx(100, abs=0.11)     # the book rounds


@given(st.sampled_from(baserates.GROUPS), st.floats(-.5, 1), st.floats(0, .3))
@example(baserates.GROUPS[0], 1.02 * 1.45 - 1, 0.0)
def test_faster_growth_is_never_more_common(g, growth, extra):
    p = np.array(g[3]) / sum(g[3])
    a, b = baserates.share_at_least(growth, p), baserates.share_at_least(growth + extra, p)
    assert 0 <= b <= a + 1e-12 <= 1 + 2e-12


def test_base_rates_match_the_book():
    p = np.array(baserates.GROUPS[-1][3]) / 100
    # 2.3 + 0.6 + 0.3 + 0.1 = 3.3% of the largest companies grew 15% or more a year after inflation
    assert baserates.share_at_least(1.15 * 1.02 - 1, p) == pytest.approx(.033, abs=1e-9)
    names, share, edges = baserates.bands(p)
    assert len(names) == len(share) == len(edges) and share.sum() == pytest.approx(p.sum())
    assert baserates.group_for(1e9) is None and baserates.group_for(float("nan")) is None
    assert baserates.group_for(4e11)[0] == "more than $70B"


# ---- judging forecasts

def test_a_forecast_never_beats_itself(tests):
    c = bt.compare_scores(tests, tests)
    assert c["gain"] == 0 and not c["clear"]


def test_comparison_agrees_with_the_range_score(tests):
    c = bt.compare_scores(tests, tests, other_prefix="tb")
    assert c["gain"] == pytest.approx(1 - bt.score_range(tests)["score"] / bt.score_range(tests, "tb")["score"])
    assert c["ci"][0] < c["gain"] < c["ci"][1]


def test_odds_check_spots_good_and_bad_odds(tests):
    up = (tests["actual"] > 0).astype(float)
    assert bt.up_score(tests.assign(prob_up=.5 + .4 * (up - .5) * 2))["gain_ci"][0] > 0      # knows the answer
    assert bt.up_score(tests.assign(prob_up=.5 - .4 * (up - .5) * 2))["gain_ci"][1] < 0      # always backwards
    curve = bt.up_curve(tests)
    assert curve["tests"].sum() == len(tests) and curve["said"].is_monotonic_increasing


def test_the_simple_guess_only_sees_the_past(tests):
    """Changing results after a date can't change how the guess scored before it."""
    d = tests.sort_values("asof")
    early = d[d["end"] <= d["asof"].quantile(.5)]
    flipped = d.copy()
    late = flipped["end"] > d["asof"].quantile(.5)
    flipped.loc[late, "actual"] *= -1
    again = flipped.loc[early.index]
    assert bt.up_score(early)["base_brier"] == bt.up_score(again)["base_brier"]
    # The first forecasts have seen nothing, so the guess is exactly 50%
    first = d[d["asof"] == d["asof"].min()]
    assert bt.up_score(first)["base_brier"] == pytest.approx(.25)


def test_landing_spots_describe_the_problem(tests):
    even = tests.assign(pit=np.linspace(0, 1, len(tests)))
    assert bt.pit_bars(even)["share"].to_numpy() == pytest.approx(np.full(10, .1), abs=.003)
    assert "too narrow" in bt.pit_reading(tests.assign(pit=np.where(np.arange(len(tests)) % 2, .02, .98)))
    assert "too wide" in bt.pit_reading(tests.assign(pit=np.where(np.arange(len(tests)) % 2, .45, .55)))
    assert "too hopeful" in bt.pit_reading(tests.assign(pit=.2))


# ---- practise on the past

def test_practice_hides_the_future(u):
    """The clues must be identical when everything after the date is rewritten."""
    rng = np.random.default_rng(0)
    for _ in range(20):
        r = practice.new_round(u["prices"], u["market"], rng)
        p, m = u["prices"][r["ticker"]].copy(), u["market"].copy()
        a = practice.clues(p, m, r["asof"])
        p[p.index > r["asof"]] *= 5
        m[m.index > r["asof"]] *= .2
        b = practice.clues(p, m, r["asof"])
        assert all(np.array_equal(a[k], b[k]) for k in a)
        assert a["stock"][0] == 100 and r["end"] <= u["market"].index[-1]


def test_practice_scores_both_sides_the_same_way(u):
    r = practice.new_round(u["prices"], u["market"], np.random.default_rng(1))
    out = practice.reveal(r, u["prices"][r["ticker"]], u["market"], -.5, .5, u["rates"], u["earnings"][r["ticker"]])
    same = practice.reveal(r, u["prices"][r["ticker"]], u["market"], out["tool_lo"], out["tool_hi"], u["rates"], u["earnings"][r["ticker"]])
    assert same["you_score"] == same["tool_score"] and same["you_in"] == same["tool_in"]
    t = practice.tally([out, same])
    assert t["n"] == 2 and t["tool_width"] == pytest.approx(out["tool_hi"] - out["tool_lo"])


# ---- the thesis

fields = st.fixed_dictionaries({k: st.text(max_size=60) for k in report.TEXT} | {"view": st.sampled_from([None, *report.VIEWS]), "owns": st.booleans()})


@given(fields)
def test_a_saved_thesis_comes_back_unchanged(f):
    d = report.from_json(report.to_json("AAPL", f, 101.5, "USD", "2026-12-23").encode())
    assert d["fields"] == f and d["price"] == 101.5 and d["ticker"] == "AAPL"


@pytest.mark.parametrize("bad", [b"", b"[]", b"{}", b"\xff\xfe", b'{"format": "stock-analyzer-thesis"}', b'{"format": "other", "fields": {}, "ticker": "A"}'])
def test_a_wrong_file_is_refused_politely(bad):
    with pytest.raises(ValueError, match="isn't a thesis"):
        report.from_json(bad)


def test_odd_values_in_a_saved_file_are_dropped():
    raw = {"format": report.FORMAT, "ticker": "x" * 99, "price": "NaN", "fields": {"claim": 5, "wrong": "w" * 9999, "view": "Buy!", "owns": "yes", "extra": "x"}}
    d = report.from_json(json.dumps(raw).encode())
    assert d["price"] is None and len(d["ticker"]) == 15
    assert d["fields"] == {"wrong": "w" * report.MAX_TEXT, "view": None, "owns": False}


def test_report_cannot_run_code_typed_into_it():
    evil = "<script>alert(1)</script>"
    page = report.html_page(evil, evil, evil, {k: evil for k in report.TEXT} | {"view": report.VIEWS[0], "owns": True}, [(evil, evil)], [(evil,) * 3], evil)
    assert "<script" not in page and page.count("&lt;script&gt;") > 15


def test_thesis_checklist():
    assert not any(report.parts_done({}).values())
    full = {k: "x" for k in report.TEXT} | {"view": report.VIEWS[1]}
    assert all(report.parts_done(full).values())
    assert not report.parts_done(full | {"sign1": " ", "sign2": ""})["At least two risks, each with an early sign"]
