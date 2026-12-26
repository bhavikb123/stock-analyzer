"""Why 80%, what makes a range wide, and why past forecasts missed."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import loaders
from stockapp import risk
from stockapp.model import RANGES, ModelConfig, expected_vol, raw_beta, textbook_range

ROOT = Path(__file__).resolve().parents[1]


def series(x, days):
    return pd.Series(100 * np.exp(np.cumsum(x)), days)


@pytest.fixture(scope="module")
def world():
    rng, days = np.random.default_rng(5), pd.bdate_range("2021-01-04", periods=1200)
    m, sec, own = (rng.normal(0, v, len(days)) for v in (.010, .008, .012))
    return {"market": series(m, days), "sector": series(m + sec, days), "stock": series(1.5 * m + sec + own, days), "days": days, "own": own, "m": m}


def test_swing_shares_add_up_and_find_the_truth(world):
    out = risk.swing_sources(world["stock"], world["market"], world["sector"])
    assert sum(out.values()) == pytest.approx(1) and min(out.values()) >= 0
    total = 1.5**2 * .010**2 + .008**2 + .012**2
    for k, v in (("market", 1.5**2 * .010**2), ("sector", .008**2), ("own", .012**2)):
        assert out[k] == pytest.approx(v / total, abs=.10)


def test_market_share_is_beta_squared_times_market_variance(world):
    from stockapp.model import raw_beta
    r = np.log(pd.concat([world["stock"], world["market"]], axis=1)).iloc[-521:]
    r = (r - r.shift(5)).dropna()
    b = raw_beta(world["stock"], world["market"])
    out = risk.swing_sources(world["stock"], world["market"])
    assert out["market"] == pytest.approx(b**2 * r.iloc[:, 1].var() / r.iloc[:, 0].var())
    assert out["sector"] == 0 and out["own"] == pytest.approx(1 - out["market"])


def test_short_history_gives_no_split(world):
    assert risk.swing_sources(world["stock"].iloc[:150], world["market"]) == {}


def test_report_day_share():
    assert risk.report_day_share(4, 1, 252) == pytest.approx(4 / 252)
    assert risk.report_day_share(4, 3, 252) == pytest.approx(36 / 284)


def _miss(i, j, actual, idx, days):
    return {"asof": days[i], "end": days[j], "q10": -.08, "q50": .005, "q90": .08, "beta_raw": 1.2, "actual": actual, "index": idx, "inside": int(-.08 <= actual <= .08)}


def test_a_miss_is_split_into_parts_that_add_up():
    days = pd.bdate_range("2024-01-01", periods=90)
    m, x = np.zeros(90), np.zeros(90)
    m[10], x[10] = -.10, -.12                       # the market falls 10%, beta 1.2
    x[35] = .15                                     # a good earnings report
    x[70] = -.11                                    # its own news
    stock, market = series(x, days), series(m, days)
    tests = pd.DataFrame([_miss(5, 26, -.12, -.10, days), _miss(26, 47, .15, 0, days), _miss(47, 68, 0, 0, days), _miss(68, 89, -.11, 0, days)])
    out = risk.explain_misses(tests, stock, market, pd.DataFrame(index=[days[35]]))
    assert out["reason"].tolist() == ["market", "own", "own"] and out["report"].tolist() == [False, True, False]     # the third forecast was right, so it's not listed
    assert (out["market"] + out["own"]).tolist() == pytest.approx(out["actual"].tolist())
    assert risk.explain_misses(tests.iloc[2:3], stock, market, None).empty


def test_a_miss_can_be_its_industrys_fault(world):
    """The industry falls 20% in the window while the market stands still. The stock follows its industry one for one."""
    days = world["days"]
    m, sec = world["m"].copy(), np.log(world["sector"]).diff().fillna(0).to_numpy() - world["m"]
    m[1101:1122], sec[1101:1122] = 0, -.01
    stock, market, sector = (series(x, days) for x in (1.5 * m + sec + world["own"] * .2, m, m + sec))
    actual = float(np.log(stock.iloc[1121] / stock.iloc[1100]))
    t = pd.DataFrame([{**_miss(1100, 1121, actual, float(np.log(market.iloc[1121] / market.iloc[1100])), days), "beta_raw": 1.5}])
    out = risk.explain_misses(t, stock, market, None, sector).iloc[0]
    assert out["reason"] == "sector" and out["sector"] == pytest.approx(-.21, abs=.05)
    assert out["market"] + out["sector"] + out["own"] == pytest.approx(actual)


def test_saved_study_has_every_range_and_risk_group():
    d = json.loads((ROOT / "research" / "results.json").read_text())
    for h, r in d.items():
        lv = r["levels"]
        assert lv["80"] == r["caught"] and lv["50"] < lv["80"] < lv["95"]
        assert set(lv) == {str(k) for k in RANGES}
        g = r["by_risk"]
        assert sum(g[k]["tests"] for k in ("calm", "normal", "wild")) == r["tests"]
        assert sum(g[k]["tests"] * g[k]["80"] for k in ("calm", "normal", "wild")) / r["tests"] == pytest.approx(r["caught"], abs=.002)
        assert g["calm"]["width"] < g["normal"]["width"] < g["wild"]["width"]


def test_older_years_and_wildest_stocks_are_saved_too():
    d = json.loads((ROOT / "research" / "results.json").read_text())
    for r in d.values():
        assert r["older"]["to"] < r["from"] and set(r["older"]["levels"]) == {"50", "80", "95"}
        assert r["textbook_caught"] == r["textbook_by_years"]["3"]["caught"]
        x = r["by_risk"]["very_wild"]
        assert x["80"] + x["below"] + x["above"] == pytest.approx(1, abs=.002) and x["tests"] < r["by_risk"]["wild"]["tests"]


def test_expected_volatility_can_be_checked_on_a_calculator(world):
    v = expected_vol(np.log(world["stock"]).diff().dropna(), ModelConfig())
    shown = [round(v[k], 3) for k in ("recent", "year", "typical")]             # what the boxes on the page say
    assert shown[0]**.5 * shown[1]**.2 * shown[2]**.3 == pytest.approx(v["vol"], abs=.0006)


def test_textbook_gets_the_whole_three_years():
    r = np.r_[np.full(252, .01), np.full(504, 0.0)]
    assert textbook_range(r, 252)[1] == pytest.approx(r.mean() * 252)


def test_what_a_stock_did_in_a_past_crash():
    days = pd.bdate_range("2019-01-01", "2021-01-01")
    p = pd.Series(100.0, days)
    p.loc["2020-03-23":] = 70.0
    for falls in risk.CRASHES.values():
        a, b, c = (risk.crash_move(p, start, end) for start, end, _ in falls.values())
        assert np.isnan(a) and b == pytest.approx(-.30) and np.isnan(c)
    us, ca = (list(x) for x in risk.CRASHES.values())
    assert us == ca


def test_crash_table_tells_a_young_stock_from_a_failed_download(monkeypatch):
    from types import SimpleNamespace

    import loaders
    days = pd.bdate_range("2016-01-01", "2023-01-01")
    s = SimpleNamespace(ticker="X", bench="S&P/TSX Composite", sample=False, prices=pd.Series(100.0, days))
    old = pd.bdate_range("2007-09-03", "2009-04-30")
    for got, want in ((None, "nan"), (pd.Series(dtype=float), "None"), (pd.Series(np.linspace(100, 50, len(old)), old), "fell")):
        monkeypatch.setattr(loaders, "_quiet", lambda *a, got=got: got)
        t = loaders.crash_table(s)
        fall, move = t["2008 financial crisis"]
        assert fall == -.50 and (move is None if want == "None" else np.isnan(move) if want == "nan" else -.5 < move < -.2)
        assert t["COVID crash, 2020"] == (-.37, 0)


def test_only_changes_that_can_be_tested_are_tested():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/forecast.py").run()
    next(x for x in at.slider if x.label == "Analyst price targets").set_value(100).run()
    said = " ".join(m.value for m in at.markdown)
    assert not at.exception and "We can't test this one" not in said and "We went back over the last 5 years" in said       # dated targets exist, so it can be tested
    both = loaders.formula_id(ModelConfig(w_target=100, w_factor=0)), loaders.formula_id(ModelConfig())
    assert both[0] != both[1]
    without = [loaders.formula_id(ModelConfig(w_factor=a, w_capm=b, w_target=c), False, False) for a, b, c in ((80, 0, 20), (0, 60, 40), (30, 70, 0))]
    assert len(set(without)) == 1                                       # in Canada these are all plain CAPM


def test_your_formula_always_adds_up_to_100():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    for k, v in {"capm": 10, "past": 0, "target": 0, "recent": 5, "year": 2, "typical": 3}.items():
        at.session_state[f"saved_f_{k}"] = v                    # settings from the version that used 0 to 10
    at.run()
    at.switch_page("views/forecast.py").run()
    mix = lambda: [next(x.value for x in at.slider if x.label == n) for n in ("Last 3 months", "Last year", "Typical large stock")]  # noqa: E731
    assert not at.exception and mix() == [50, 20, 30]
    next(x for x in at.slider if x.label == "Last 3 months").set_value(100).run()
    assert not at.exception and mix() == [100, 0, 0]
    assert any("Backtest" in h.value for h in at.subheader)


def test_the_pages_show_it():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/forecast.py").run()
    said = " ".join(m.value for m in at.markdown)
    assert not at.exception and "80% is the middle ground" in said and "80% range" in said
    at.switch_page("views/track_record.py").run()
    said = " ".join(m.value for m in at.markdown)
    assert not at.exception and "right only **62 and 67 times in 100**" in said and "The main cause was" in said and "the default formula expects" in said and "your formula" not in said and "If only the market moved" in said and "News that hasn't happened" in said
    table = next(t.value for t in at.table if "Whole market" in t.value.columns)
    pts = table.iloc[:, 1:].map(lambda v: round(float(re.sub(r"[*%+]", "", v)) * 10))
    assert (pts.iloc[:, 1:].sum(axis=1) == pts.iloc[:, 0]).all()


def test_a_stock_is_not_compared_with_itself(world):
    fund = world["sector"]
    heavy = np.exp((.3 * np.log(world["stock"]).diff().fillna(0) + .7 * np.log(fund).diff().fillna(0)).cumsum())     # 30% of this fund is the stock
    clean, fooled, fixed = (risk.swing_sources(world["stock"], world["market"], x, weights=(0, w)) for x, w in ((fund, 0), (heavy, 0), (heavy, .3)))
    assert fooled["sector"] > clean["sector"] + .1 and fixed["sector"] == pytest.approx(clean["sector"], abs=.02)
    assert risk.weight_in("GOOGL", "XLC") > .15 and risk.weight_in("SHOP.TO", "XIT.TO") > .2 and risk.weight_in("KO", "XLK") == 0


def test_a_sector_that_moved_the_other_way_gets_nothing(world):
    against = np.exp(2 * np.log(world["market"]) - np.log(world["sector"]))
    out = risk.swing_sources(world["stock"], world["market"], against)
    assert out["sector"] == 0 and sum(out.values()) == pytest.approx(1)


def test_beta_range_holds_the_true_beta(world):
    lo, hi = risk.beta_range(world["stock"], world["market"])
    assert lo < 1.5 < hi and lo < raw_beta(world["stock"], world["market"]) < hi


def test_a_formula_that_rules_out_a_loss_gets_a_warning(monkeypatch):
    import loaders
    monkeypatch.setattr(loaders, "is_custom", lambda: True)
    ends = {False: np.linspace(-.02, .8, 100), True: np.linspace(-.4, .5, 100)}
    monkeypatch.setattr(loaders, "get_forecast", lambda s, h, standard=False: {"endings": ends[standard]})
    assert "chance of losing money" in loaders.rosy(None, 252) and "not the company" in loaders.rosy(None, 252)
    ends[False] = ends[True]
    assert loaders.rosy(None, 252) == ""


# ---- a share price leaves out the dividends it pays

def test_real_prices_undo_the_dividend_adjustment():
    from stockapp.dividends import share_prices
    days = pd.bdate_range("2025-01-01", periods=300)
    real = pd.Series(100 + np.sin(np.arange(300) / 9) * 8, days)
    paid = pd.Series([1.0, 1.5, 2.0], days[[50, 120, 250]])
    f = pd.Series(1.0, days)
    for d, x in paid.items():
        i = days.get_loc(d)
        f.iloc[:i] *= 1 - x / real.iloc[i - 1]
    pd.testing.assert_series_equal(share_prices(real * f, paid), real)
    assert share_prices(real, None) is real


def test_the_forecast_price_leaves_out_dividends_and_the_loss_risk_does_not(monkeypatch):
    s = loaders.load("DEMO01", True)
    monkeypatch.setattr(loaders, "analyst_view", lambda s: None)            # a target adds the dividend, so leave it out here
    got = {}
    for y in (0.0, .05):
        monkeypatch.setattr(loaders, "dividend_yield", lambda s, y=y: y)
        got[y] = loaders.get_forecast(s, 252)
    none, some = got[0.0], got[.05]
    for q in ("q10", "q50", "q90", "q2", "q97"):
        assert np.exp(some[q] - none[q]) == pytest.approx(1 / 1.05)
    assert some["paths"][:, 0] == pytest.approx(s.price) and np.median(some["paths"][:, -1]) == pytest.approx(s.price * np.exp(some["q50"]), rel=1e-3)
    assert loaders.chance_of_loss(some) == loaders.chance_of_loss(none) and some["dividends"] == pytest.approx(.05 * s.price)
