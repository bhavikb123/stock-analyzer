"""The forecast's direction: size, value and momentum, and analysts' targets weighted by how new they are and by the firm's record."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import loaders
from stockapp import analysts, factors
from stockapp import backtest as bt
from stockapp.model import ModelConfig, blend_return, forecast

ROOT = Path(__file__).resolve().parents[1]
DAY = pd.Timestamp("2026-06-01")
RECORDS = {"start": .2, "usual": {"2025-01-01": .2, "2026-01-01": .25}, "firms": {"Good": {"2026-01-01": [3000, -.03]}, "Bad": {"2026-01-01": [3000, .03]}, "Old": {"2025-01-01": [500, .0]}}}


def rows(*x):
    return pd.DataFrame([{"date": pd.Timestamp(d), "firm": f, "rating": "Buy", "target": t, "was": np.nan} for d, f, t in x])


# ---- analysts

def test_new_and_accurate_targets_count_for_more():
    t = analysts.weigh(rows(("2026-05-20", "Good", 110), ("2026-05-20", "Bad", 90), ("2026-05-20", "Unknown", 100), ("2026-02-19", "Good too", 100)), 100, DAY, RECORDS).set_index("firm")
    assert t["share"].sum() == pytest.approx(1)
    assert t["share"]["Good"] > t["share"]["Bad"] > t["share"]["Unknown"] > t["share"]["Good too"]
    assert t["share"]["Unknown"] / t["share"]["Good too"] == pytest.approx(2)                        # 90 days older counts for half
    assert t["miss"]["Good"] < .25 < t["miss"]["Bad"] and t["past"]["Unknown"] == 0


def test_only_each_firms_latest_sound_target_from_the_last_year_is_used():
    t = analysts.weigh(rows(("2026-05-20", "A", 110), ("2026-03-20", "A", 90), ("2025-05-01", "B", 100), ("2026-06-02", "C", 100), ("2026-05-01", "D", 900), ("2026-05-01", "E", 105)), 100, DAY, RECORDS)
    assert set(t["firm"]) == {"A", "E"} and t.set_index("firm")["target"]["A"] == 110
    assert np.isnan(analysts.average(t))                                    # two firms are too few


def test_a_record_is_only_used_once_it_was_known():
    assert analysts.record_asof(RECORDS, pd.Timestamp("2024-06-01")) == (.2, {})
    assert set(analysts.record_asof(RECORDS, pd.Timestamp("2025-06-01"))[1]) == {"Old"}
    assert set(analysts.record_asof(RECORDS, DAY)[1]) == {"Good", "Bad"}


def test_targets_from_before_a_split_are_put_in_todays_shares():
    raw = pd.DataFrame({"Firm": ["A", "A"], "ToGrade": ["Buy", "Buy"], "currentPriceTarget": [1200.0, 130.0], "priorPriceTarget": [1100.0, 1200.0]}, index=pd.to_datetime(["2024-05-01", "2024-07-01"]))
    t = analysts.tidy(raw, pd.Series([10.0], index=pd.DatetimeIndex(["2024-06-10"], tz="America/New_York")))
    assert t["target"].tolist() == [130, 120] and t["was"].iloc[1] == 110
    assert analysts.tidy(None).empty


def test_a_target_becomes_a_return_with_dividends():
    days = pd.bdate_range(end=DAY, periods=400)
    shares = pd.Series(100.0, days)
    total = pd.Series(np.linspace(.9, 1, 400) * 100, days)                  # flat price, rising with dividends
    t = rows(*[("2026-05-20", f"F{k}", 110) for k in range(6)])
    r = analysts.expected_return(t, shares, total, DAY, RECORDS)
    assert r == pytest.approx(.10 + total.iloc[-1] / total.iloc[-253] - 1)
    assert analysts.expected_return(t, shares, total, pd.Timestamp("2026-05-01"), RECORDS) is None         # nobody had set one yet


def test_saved_analyst_study_holds_totals_only():
    d = json.loads((ROOT / "research" / "analyst_results.json").read_text())
    assert d["with_outcome"] > 100_000 and .1 < d["typical_miss"] < .3
    for f in d["records"]["firms"].values():
        assert all(n >= 20 and abs(x) < .5 for n, x in f.values())
    a, b = (d["study"][k] for k in ("2013-2018", "2019-2025"))
    for s in (a, b):                                                        # what the page says about them
        w = s["weight_on_analysts"]
        assert s["miss"]["only freshness"] < s["miss"]["all the same"] and w["40%"] > w["0%"] and w["20%"] < w["0%"] + .0005
    assert min(b["weight_on_analysts"], key=b["weight_on_analysts"].get) == "20%"


# ---- size, value and momentum

@pytest.fixture(scope="module")
def world():
    rng, days = np.random.default_rng(4), pd.bdate_range("2021-01-04", periods=1300)
    f = pd.DataFrame(rng.normal(.0002, .008, (1300, 4)), days, ["market", *factors.NAMES]).assign(safe=.0001)
    r = f["safe"] + 1.1 * f["market"] - .5 * f["size"] + .8 * f["value"] + .4 * f["momentum"] + rng.normal(0, .004, 1300)
    return f, 100 * (1 + r).cumprod()


def test_loadings_find_the_truth_and_are_pulled_toward_zero(world):
    f, p = world
    b = factors.loadings(p, f, p.index[-1])
    assert [b[n] for n in factors.NAMES] == pytest.approx([-.5 * factors.SHRINK, .8 * factors.SHRINK, .4 * factors.SHRINK], abs=.06)


def test_the_addition_is_loading_times_half_the_premium_and_never_looks_ahead(world):
    f, p = world
    asof = p.index[-1]
    a = factors.addition(p, f, asof)
    assert a["total"] == pytest.approx(sum(a["loadings"][n] * f.loc[:asof - factors.LAG, n].mean() * 252 / 2 for n in factors.NAMES))
    changed = f.copy()
    changed.loc[asof - factors.LAG + pd.Timedelta(days=1):] = .05                # what French hadn't published yet
    assert factors.addition(p, changed, asof) == a
    assert factors.addition(p, None, asof) is None and factors.addition(p.iloc[-300:], f, asof) is None


def test_frenchs_files_are_read():
    text = "This file...\n\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n19630701,   -0.67,    0.00,   -0.34,   -0.01,    0.16,    0.01\n19630702,    0.79,  -99.99,    0.26,   -0.07,   -0.20,    0.01\n\nCopyright\n"
    d = factors.parse(text, ["market", "size", "value", "profit", "invest", "safe"])
    assert d["market"].tolist() == pytest.approx([-.0067, .0079]) and np.isnan(d["size"].iloc[1]) and d.index[0] == pd.Timestamp("1963-07-01")


# ---- the mix

def test_a_part_without_data_leaves_its_weight_to_the_others():
    c = ModelConfig(target_return=.20)
    assert blend_return(c, .08, .3, .10) == pytest.approx(.8 * .10 + .2 * .20)
    assert blend_return(c, .08, .3) == pytest.approx(.8 * .08 + .2 * .20)                 # no factor data: CAPM
    assert blend_return(ModelConfig(), .08, .3, .10) == pytest.approx(.10)               # no target


def test_the_backtest_uses_only_targets_from_before_each_date(world):
    f, p = world
    market = 100 * (1 + f["market"] + f["safe"]).cumprod()
    t = rows(*[(d, f"F{k}", 300.0) for d in ("2024-01-02", "2024-09-02", "2025-05-01") for k in range(6)]).sort_values("date", ascending=False)
    t["target"] = t["date"].map(lambda d: p.loc[:d].iloc[-1] * 1.3)
    d = bt.backtest({"X": p}, market, 21, 500, factors=f, targets={"X": (t, p)}, records=RECORDS, n_sims=200)
    assert d.loc[d["asof"] < "2024-01-02", "analysts"].sum() == 0 and d.loc[d["asof"] > "2024-01-02", "analysts"].mean() > .9
    late = bt.backtest({"X": p}, market, 21, 500, factors=f, targets={"X": (t[t["date"] < "2024-06-01"], p)}, records=RECORDS, n_sims=200)
    same = d["asof"] < "2024-09-02"
    assert np.allclose(d.loc[same, "q50"], late.loc[same, "q50"])


def test_the_pages_formula_is_the_default_one(monkeypatch):
    s = loaders.load("DEMO01", True)
    c, w = loaders.formula(s, True), loaders.FORMULA
    d = ModelConfig()
    assert (d.w_factor, d.w_capm, d.w_past, d.w_target) == tuple(w[k] for k in loaders.DIRECTION) == (c.w_factor, c.w_capm, c.w_past, c.w_target)
    assert (d.v_recent, d.v_year, d.v_typical) == tuple(w[k] for k in loaders.VOLATILITY)
    v = loaders.analyst_view(s)
    assert v["firms"] is not None and c.target_return == pytest.approx(v["target"] / s.price - 1 + loaders.dividend_yield(s))
    f = loaders.get_forecast(s, 252)
    assert f["expected_return"] == pytest.approx(.8 * f["factor_return"] + .2 * c.target_return)
    monkeypatch.setattr(loaders, "firm_targets", lambda s: None)
    assert loaders.analyst_view(s) == {"target": s.analyst["targets"]["mean"], "plain": s.analyst["targets"]["mean"], "firms": None, "old": None}


def test_an_out_of_date_list_still_weighs_the_firms_around_todays_plain_average():
    from dataclasses import replace
    s = loaders.load("DEMO01", True)
    firms = s.analyst["firms"]
    late = replace(s, analyst=s.analyst | {"firms": firms[firms["date"] < s.asof - pd.Timedelta(days=40)]})
    v = loaders.analyst_view(late)
    f, plain = v["firms"], s.analyst["targets"]["mean"]
    assert v["old"] is not None and len(f) >= 5
    assert v["target"] == pytest.approx(plain * (f["target"] * f["share"]).sum() / f["target"].mean()) and v["target"] != plain
    assert loaders.analyst_view(s)["old"] is None


def test_a_slider_moved_there_and_back_is_the_default_formula_again():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/forecast.py").run()
    said = lambda: " ".join(x.value for x in [*at.markdown, *at.caption])  # noqa: E731
    slider = lambda n: next(x for x in at.slider if x.label == n)  # noqa: E731
    assert not at.exception and "your own formula" not in said() and "Whose target" in " ".join(h.value for h in at.subheader)
    slider("Last 3 months").set_value(70).run()
    assert "your own formula" in said()
    slider("Last 3 months").set_value(50).run()
    assert not at.exception and "your own formula" not in said()


def test_links_can_open_the_analyst_tab():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.query_params["show"] = "analysts"
    at.run()
    at.switch_page("views/forecast.py").run()
    assert not at.exception and [t.label for t in at.tabs][:2] == ["Forecast", "Analyst expectations"]


def test_forecast_needs_no_factors():
    s = loaders.load("DEMO02", True)
    f = forecast(s.prices, s.market, s.asof, 21, ModelConfig(n_sims=200), s.rates)
    assert f["factors"] is None and f["expected_return"] == pytest.approx(f["capm_return"])
