import numpy as np
import pandas as pd
import pytest

from stockapp import backtest as bt
from stockapp import dcf, fundamentals, learn, peers, risk, scorecard
from stockapp.data import consensus
from stockapp.model import TYPICAL_VOL, ModelConfig, blend_return, capm, earnings_steps, expected_vol, forecast, raw_beta, simulate, widen
from stockapp.synthetic import fake_universe


@pytest.fixture(scope="module")
def u():
    return fake_universe(12, seed=3)


@pytest.fixture(scope="module")
def tests(u):
    return bt.backtest(u["prices"], u["market"], 21, 1260, u["earnings"], u["rates"], n_sims=600)


# ---- honesty

def test_no_look_ahead(u):
    """Rewriting everything after the forecast date must not change the forecast at all."""
    tk = "DEMO01"
    p, m, e, r = u["prices"][tk], u["market"], u["earnings"][tk], u["rates"]
    asof = p.index[1500]
    a = forecast(p, m, asof, 21, ModelConfig(n_sims=500), r, e, seed=1)
    p2, m2, e2, r2 = p.copy(), m.copy(), e.copy(), r.copy()
    p2.iloc[1501:] *= 3
    m2.iloc[1501:] *= 0.4
    r2.iloc[1501:] = 0.2
    e2 = e2[e2.index <= asof]                      # future earnings dates removed entirely
    b = forecast(p2, m2, asof, 21, ModelConfig(n_sims=500), r2, e2, seed=1)
    for k in ("q10", "q50", "q90", "beta", "expected_return", "vol_now", "earnings_mult"):
        assert a[k] == b[k]


def test_backtest_no_look_ahead(u):
    """Same check through the whole backtest: early rows can't depend on later prices."""
    tk = "DEMO02"
    base = bt.backtest({tk: u["prices"][tk]}, u["market"], 21, 400, {tk: u["earnings"][tk]}, u["rates"], 300)
    cut = base["end"].iloc[5]
    p2 = u["prices"][tk].copy()
    p2[p2.index > cut] *= 2
    again = bt.backtest({tk: p2}, u["market"], 21, 400, {tk: u["earnings"][tk]}, u["rates"], 300)
    pd.testing.assert_frame_equal(base.iloc[:6], again.iloc[:6])


def test_windows_do_not_overlap_and_split_is_clean(tests):
    one = tests[tests["ticker"] == "DEMO01"].sort_values("asof")
    assert (one["asof"].iloc[1:].to_numpy() >= one["end"].iloc[:-1].to_numpy()).all()
    train, test = learn.time_split(tests)
    assert train["end"].max() <= test["asof"].min()


# ---- the formula

def test_average_price_grows_at_expected_return():
    z = np.random.default_rng(0).standard_normal(756)
    end = simulate(z, 0.10, 0.24, 252, 60000, seed=2, keep_paths=False)
    assert np.exp(end).mean() == pytest.approx(1.10, abs=0.012)


def test_expected_swings_mix_recent_year_and_typical():
    rng = np.random.default_rng(1)
    calm, wild = rng.standard_normal(700) * 0.01, rng.standard_normal(40) * 0.04
    now, before = (expected_vol(pd.Series(x), ModelConfig()) for x in (np.r_[calm, wild], np.r_[wild, calm]))
    assert now["vol"] > 1.5 * before["vol"]                       # a rough patch counts more when it's recent
    only = expected_vol(pd.Series(np.r_[calm, wild]), ModelConfig(v_recent=0, v_year=0, v_typical=1))
    assert only["vol"] == pytest.approx(TYPICAL_VOL)      # weight 100% on "typical" gives exactly that
    # The default pulls an unusually calm stock up, toward a typical one
    assert before["recent"] < before["vol"] < TYPICAL_VOL


def test_consensus_reads_the_ratings():
    r = dict.fromkeys(("strongBuy", "buy", "hold", "sell", "strongSell"), 0)
    assert "buy" in consensus({**r, "strongBuy": 2, "buy": 9}).lower()
    assert "hold" in consensus({**r, "hold": 9}).lower()
    assert "sell" in consensus({**r, "sell": 9}).lower()


def test_range_keeps_its_promise():
    """On data where we know the truth, an 80% range should catch about 80%."""
    big = fake_universe(30, seed=11)
    df = bt.backtest(big["prices"], big["market"], 21, 1260, big["earnings"], big["rates"], n_sims=600)
    s = bt.score_range(df)
    assert 0.75 < s["coverage"] < 0.85
    assert s["score"] < bt.score_range(df, "tb")["score"]    # and beats the old formula


def test_beta_does_not_depend_on_the_weekday(u):
    m = u["market"]
    for t in list(u["prices"])[:6]:
        b = [raw_beta(u["prices"][t].iloc[:len(u["prices"][t]) - k], m) for k in range(6)]
        assert max(b) - min(b) < 0.08
    assert raw_beta(m, m) == pytest.approx(1)


def test_capm_and_widen():
    assert capm(0.04, 1.5, 0.05) == pytest.approx(0.115)
    x = np.array([-1.0, 0.0, 1.0])
    assert np.allclose(widen(x, 2.0), [-2, 0, 2])


def test_earnings_steps():
    idx = pd.DatetimeIndex(["2026-01-15"])
    e = pd.DataFrame({"surprise_pct": [1.0]}, index=idx)
    assert earnings_steps(pd.Timestamp("2026-03-20"), 63, e) == [19]
    assert earnings_steps(pd.Timestamp("2026-03-20"), 5, e) == []


# ---- learning

def test_learning_fixes_a_range_that_is_too_narrow(tests):
    d = tests.copy()
    for q in ("q10", "q90"):
        d[q] = d["q50"] + 0.5 * (d[q] - d["q50"])
    out = learn.learn_range(d)
    assert out["helped"] and out["scale_tested"] > 1.5
    assert abs(out["after"]["coverage"] - 0.8) < abs(out["before"]["coverage"] - 0.8)


def test_portfolio_of_everything_matches_equal_weight(tests):
    pf = bt.portfolio(tests, pd.Series(True, index=tests.index), 21, cost=0.0)
    assert np.allclose(pf["growth"]["Calls"], pf["growth"]["All stocks"])


# ---- risk

def test_risk_numbers():
    s = pd.Series([100, 120, 60, 90, 130.0])
    assert risk.max_drawdown(s) == pytest.approx(0.5)
    x = np.random.default_rng(0).normal(0, 0.1, 50000)
    assert 0 < risk.value_at_risk(x) < risk.conditional_var(x)


def test_attribution_adds_up(u):
    a = risk.attribution(u["prices"]["DEMO01"], u["market"], 0.04)
    assert a["from_cash"] + a["from_market"] + a["alpha"] == pytest.approx(a["total"], abs=1e-9)


# ---- valuation

BASE = dcf.DCFInputs(revenue=1000, growth=0.0, margin_now=0.2, margin_target=0.2, wacc=0.10, terminal_growth=0.0,
                     tax=0.25, sales_to_capital=2, terminal_roic=0.15, debt=200, cash=100, minority=0, shares=100)


def test_dcf_matches_a_hand_calculation():
    # No growth: 150 of cash a year forever, arriving mid-year. 150 / 0.10 * 1.1^0.5 = 1573.2
    v = dcf.value(BASE)
    assert v["enterprise"] == pytest.approx(1500 * 1.1**0.5, rel=1e-9)
    assert v["per_share"] == pytest.approx((1500 * 1.1**0.5 - 100) / 100, rel=1e-9)


def test_dcf_starting_guesses(u):
    s = pd.DataFrame({y: {"revenue": 100e9 * 1.10 ** k, "op_income": m * 100e9 * 1.10 ** k, "pretax": 20e9, "tax": 4e9, "debt": 10e9, "cash_inv": 5e9,
                          "equity": 60e9, "goodwill": 30e9, "minority": 0.0, "preferred": 0.0, "interest": 5e8}
                      for k, (y, m) in enumerate(((2023, .10), (2024, .20), (2025, .30)))})
    co = {"market_cap": 500e9, "shares": 1e9}
    i, _, notes = dcf.default_inputs(s, co, 0.10, 0.045, 0.22, 1.0)
    assert notes["from_analysts"] and i.growth == pytest.approx(dcf.average_growth(dcf.growth_path(0.22, 0.10)))
    assert i.margin_target == pytest.approx(0.25)                                   # an average, without the year at a third of today's margin
    assert i.sales_to_capital == pytest.approx(121 / 35)                             # goodwill left out
    assert dcf.default_inputs(s, co, 0.10, 0.045, float("nan"), 1.0)[0].growth == pytest.approx(dcf.average_growth(dcf.growth_path(0.10, 0.10)))
    # A very safe company can't get a long-run growth rate that makes the value explode
    safe = dcf.default_inputs(s, co, 0.055, 0.045, 0.05, 1.0)[0]
    assert safe.wacc - safe.terminal_growth >= dcf.MIN_GAP - 1e-9


def test_what_matters_ranks_the_biggest_guess_first():
    rows = dcf.what_matters(BASE)
    now = dcf.value(BASE)["per_share"]
    assert all(worse < now < better for _, worse, better in rows)
    spans = [better - worse for _, worse, better in rows]
    assert spans == sorted(spans, reverse=True)


def test_dcf_directions_and_reverse():
    v = dcf.value(BASE)["per_share"]
    assert dcf.value(dcf.replace(BASE, wacc=0.09))["per_share"] > v
    assert dcf.value(dcf.replace(BASE, margin_target=0.25))["per_share"] > v
    grown = dcf.replace(BASE, growth=0.08)
    assert dcf.implied_growth(BASE, dcf.value(grown)["per_share"]) == pytest.approx(0.08, abs=1e-6)
    assert dcf.value(dcf.replace(BASE, fx=1.4))["per_share"] == pytest.approx(1.4 * v)
    with pytest.raises(ValueError):
        dcf.value(dcf.replace(BASE, terminal_growth=0.10))


def test_bank_model_is_worth_book_when_it_earns_exactly_the_requirement():
    assert dcf.excess_return_value(50, 0.10, 0.4, 0.10)["per_share"] == pytest.approx(50)
    assert dcf.excess_return_value(50, 0.15, 0.4, 0.10)["per_share"] > 50


def test_statement_checks(u):
    s = u["statements"]["DEMO01"]
    assert all(c["status"] == "ok" for c in fundamentals.statement_checks(s) if "tie" in c["kind"])
    bad = s.copy()
    bad.loc["assets"] *= 1.2
    assert fundamentals.statement_checks(bad)[0]["status"] == "watch"


# ---- the parts users can change

def test_return_blend():
    assert blend_return(ModelConfig(), 0.08, 0.30) == pytest.approx(0.08)
    assert blend_return(ModelConfig(w_factor=0, w_capm=1, w_past=1), 0.08, 0.30) == pytest.approx(0.19)
    # A missing analyst target, or all weights at zero, never breaks the forecast
    assert blend_return(ModelConfig(w_factor=0, w_capm=1, w_target=5), 0.08, 0.30) == pytest.approx(0.08)
    assert blend_return(ModelConfig(w_factor=0, w_target=0), 0.08, 0.30) == pytest.approx(0.08)


def test_settings_change_the_forecast(u):
    p, m, e, r = u["prices"]["DEMO01"], u["market"], u["earnings"]["DEMO01"], u["rates"]
    def run(**kw):
        return forecast(p, m, p.index[-1], 21, ModelConfig(n_sims=800, **kw), r, e)
    base = run()
    assert run(w_past=1)["expected_return"] != base["expected_return"]
    assert run(v_typical=0)["vol"] != base["vol"]
    assert run(earnings_jumps=False)["earnings_steps"] == []
    assert run(lookback=1260)["window_start"] < base["window_start"]


def test_backtest_never_uses_todays_analyst_target(u):
    tk = "DEMO03"
    def run(cfg):
        return bt.backtest({tk: u["prices"][tk]}, u["market"], 21, 300, {tk: u["earnings"][tk]}, u["rates"], 200, cfg=cfg)
    pd.testing.assert_frame_equal(run(ModelConfig()), run(ModelConfig(w_target=9, target_return=2.0)))


def test_scorecard(u):
    def rate(tk):
        return scorecard.rate(u["company"][tk], u["statements"][tk], u["prices"][tk], u["market"], 1.0)
    m = rate("DEMO01")
    f = scorecard.factor_scores(m)
    assert m["score"].dropna().between(0, 100).all() and f.notna().all()
    # A quality can have all the weight
    assert scorecard.total(f, {"Value": 7})[1]["Value"] == 1
    assert np.isnan(scorecard.total(f, {k: 0 for k in f.index})[0])
    # Banks skip debt ratios and are judged on their equity cushion instead
    b = scorecard.factor_scores(rate("DEMO04"))
    score, share = scorecard.total(b, scorecard.STYLES["Balanced"])
    assert share.sum() == pytest.approx(1) and 0 <= score <= 100


def test_scorecard_treats_losses_as_weak_not_missing(u):
    c = dict(u["company"]["DEMO01"], pe_fwd=float("nan"), eps_fwd=-2.0, ev_ebitda=-5.0)
    m = scorecard.rate(c, u["statements"]["DEMO01"], u["prices"]["DEMO01"], u["market"], 1.0).set_index("key")
    assert m.loc["pe_fwd", "score"] == 0 and m.loc["ev_ebitda", "score"] == 0


def test_fair_value_blend():
    v = {"a": 100.0, "b": 50.0, "c": float("nan")}
    fair, share = peers.blend(v, {"a": 3, "b": 1, "c": 6})
    assert fair == pytest.approx(87.5) and share == {"a": 0.75, "b": 0.25}
    assert np.isnan(peers.blend(v, {"c": 5})[0])


def test_a_month_with_a_report_swings_more_and_one_without_swings_less():
    z = np.random.default_rng(1).standard_t(5, 700)
    width = lambda h, steps, m: np.diff(np.percentile(simulate(z, .08, .3, h, 20000, steps, m, 3, False), [10, 90]))[0]  # noqa: E731
    plain = width(21, [], 1.0)
    assert width(21, [10], 3.0) > plain * 1.08 and width(21, [], 3.0) < plain * .97
    # Three such months with one report in all add up to the volatility we asked for
    assert (width(21, [10], 3.0) ** 2 + 2 * width(21, [], 3.0) ** 2) / 3 == pytest.approx(plain ** 2, rel=.05)
