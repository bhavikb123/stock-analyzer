import numpy as np
import pandas as pd
import pytest

from stockapp import backtest as bt
from stockapp import dcf, fundamentals, learn, risk
from stockapp.model import ModelConfig, capm, earnings_steps, forecast, simulate, widen
from stockapp.synthetic import fake_universe
from stockapp.volatility import fit_garch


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
    r = np.random.default_rng(0).standard_normal(756) * 0.015
    end = simulate(fit_garch(r), 0.10, 252, 60000, seed=2, keep_paths=False)
    assert np.exp(end).mean() == pytest.approx(1.10, abs=0.012)


def test_garch_notices_a_rough_patch():
    rng = np.random.default_rng(1)
    calm, wild = rng.standard_normal(700) * 0.01, rng.standard_normal(40) * 0.04
    g = fit_garch(np.r_[calm, wild])
    assert g.next_var > 1.5 * g.long_var
    assert fit_garch(np.r_[wild, calm]).next_var < g.next_var


def test_range_keeps_its_promise():
    """On data where we know the truth, an 80% range should catch about 80%."""
    big = fake_universe(30, seed=11)
    df = bt.backtest(big["prices"], big["market"], 21, 1260, big["earnings"], big["rates"], n_sims=600)
    s = bt.score_range(df)
    assert 0.75 < s["coverage"] < 0.85
    assert s["score"] < bt.score_range(df, "tb")["score"]    # and beats the old formula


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
