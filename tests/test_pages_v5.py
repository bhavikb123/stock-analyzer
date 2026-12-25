"""Version 5 of Summary, Financials and Dividends: volatility and beta, report-day moves, inflation, and the old Method link."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stockapp import data, fundamentals, model, scorecard
from stockapp.glossary import TERMS
from stockapp.synthetic import fake_statements, fake_universe

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_beta_is_correlation_times_the_volatility_ratio():
    u = fake_universe(10)
    for tk, p in u["prices"].items():
        b = fundamentals.beta_parts(p, u["market"])
        assert b["beta"] == pytest.approx(b["correlation"] * b["stock"] / b["market"])
        assert b["beta"] == pytest.approx(model.raw_beta(p, u["market"]))           # the same number the other pages start from
        assert -1 <= b["correlation"] <= 1 and .02 < b["stock"] < 2


def test_report_day_moves_use_that_days_close():
    days = pd.bdate_range("2026-01-01", periods=60)
    p = pd.Series(100.0, days)
    p.iloc[20:] = 110.0
    e = pd.DataFrame({"report_date": [days[20], days[40], days[59] + pd.Timedelta(days=30)], "eps_estimate": [1, 1, 1.0], "eps_reported": [1.1, 1.0, np.nan],
                      "surprise_pct": [10, 0, np.nan]}, index=[days[20], days[40], days[59] + pd.Timedelta(days=30)])
    got = fundamentals.after_reports(e, p)
    assert len(got) == 2 and got["move"].tolist() == pytest.approx([.1, 0])
    assert fundamentals.after_reports(None, p).empty


def test_only_a_few_checks_reach_the_reader_and_each_says_why():
    s = fake_statements(3)
    for bank, most in ((False, 4), (True, 3)):
        shown = [c for c in fundamentals.statement_checks(s, bank, .09) if c["kind"] == fundamentals.MATTERS]
        assert 0 < len(shown) <= most and all(c["why"] for c in shown)


def test_one_volatility_everywhere_and_it_is_the_forecasts_last_year():
    u = fake_universe(5)
    for tk, p in u["prices"].items():
        v = fundamentals.volatility(p)
        f = model.forecast(p, u["market"], p.index[-1], 252, model.ModelConfig(n_sims=50))
        assert v == pytest.approx(f["vol_long"])
        assert scorecard.measure(u["company"][tk], u["statements"][tk], p, u["market"], 1.0)["vol"] == pytest.approx(v)


def test_scorecard_uses_the_same_yearly_figures_as_financials():
    u = fake_universe(5)
    for tk, s in u["statements"].items():
        v = scorecard.measure(u["company"][tk], s, u["prices"][tk], u["market"], 1.0)
        assert v["op_margin"] == pytest.approx(fundamentals.ratios(s).loc["Operating margin"].iloc[-1])
        assert v["roe"] == pytest.approx(fundamentals.roe(s)) and v["cushion"] == pytest.approx(fundamentals.cushion(s))


def test_the_cushion_leaves_out_goodwill_and_preferred_shares():
    s = fake_statements(3)
    s.loc[["equity", "preferred", "goodwill", "assets"]] = [[100.0], [10.0], [20.0], [1020.0]]
    assert fundamentals.cushion(s) == pytest.approx(.07)
    s.loc[["preferred", "goodwill"]] = np.nan
    assert fundamentals.cushion(s) == pytest.approx(100 / 1020)


def test_one_weak_cash_year_is_put_in_context():
    s = fake_statements(3)
    s.loc["cfo"] = s.loc["net_income"] * [1.1, 1.1, 1.1, .57]
    text = next(c for c in fundamentals.statement_checks(s) if c["name"] == "Cash behind the profit")["text"]
    assert "Only $0.57" in text and "$1.10 the year before, and one year can mislead" in text
    s.loc["cfo"] = s.loc["net_income"] * .57
    assert "$0.57 the year before too" in next(c for c in fundamentals.statement_checks(s) if c["name"] == "Cash behind the profit")["text"]


def test_next_years_eps_is_one_number():
    c = {"currency": "USD", "report_currency": "USD", "eps_fwd": 10.573, "pe_fwd": 26.0, "price": 275.0}
    view = {"estimates": {"eps": {"+1y": {"avg": 10.60}}}}
    assert data.one_forward_eps(c, view)["eps_fwd"] == 10.60 and data.one_forward_eps(c, view)["pe_fwd"] == pytest.approx(275 / 10.6)
    for other in ({**c, "currency": "CAD"}, {**c, "eps_fwd": 6.0}, {**c, "eps_fwd": float("nan")}, {**c, "eps_fwd": 0.0}):
        assert data.one_forward_eps(other, view) is other           # another currency or another year: leave Yahoo's own
    assert data.one_forward_eps(c, {}) is c and data.one_forward_eps(c, None) is c


@pytest.fixture
def app():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=300)
    at.session_state["keep_sample"] = at.session_state["saved_sample"] = True
    return at.run()


def words(at) -> str:
    return " ".join([x.proto.body for x in at.get("html")] + [m.value for m in at.markdown] + [x.value for k in ("caption", "subheader") for x in at.get(k)])


def test_the_pages_say_what_the_reviewers_asked_for(app):
    assert not app.exception
    w = words(app)
    assert "Volatility" in w and "Beta" in w and "analysts guess the profit per share" in w and "What they look at" in w
    fin = app.switch_page("views/financials.py").run()
    assert not fin.exception
    w = words(fin)
    assert "checks that matter to an owner" in w and "Measured beta" in w and "Correlation" in w
    sound = [e for e in fin.expander if e.label.startswith("Is the data sound?")]
    assert len(sound) == 1 and any("Prices are fresh" in m.value for m in sound[0].markdown)
    paying = next(t for t, c in fake_universe(10)["company"].items() if c["div_yield"] > 0)
    next(x for x in app.selectbox if x.label == "Company").set_value(paying).run()
    div = app.switch_page("views/dividends.py").run()
    assert not div.exception and "Growth after inflation" in words(div) and "keep up with prices" in words(div)


def test_the_old_method_page_is_gone_but_its_link_works():
    source = Path(APP).read_text()
    assert not (Path(APP).parent / "views/method.py").exists() and 'url_path="method", visibility="hidden"' in source


def test_every_term_used_on_these_pages_is_explained():
    for k in ("correlation", "real", "volatility", "beta", "surprise", "target", "guidance", "ratings", "ex_div", "payout"):
        assert TERMS[k]["what"] and TERMS[k]["why"]


def test_a_half_answer_from_yahoo_is_named_and_not_kept(monkeypatch):
    import streamlit as st

    import loaders
    st.cache_data.clear()
    calls = []

    class Api:
        @staticmethod
        def get_company(tk):
            calls.append(tk)
            return {"op_margin": .3 if len(calls) > 1 else float("nan"), "currency": "USD", "report_currency": "USD", "eps_fwd": 1.0, "price": 10.0}
        get_statements = staticmethod(lambda tk: "reports")
        get_earnings = staticmethod(lambda tk: None)
        get_analyst = staticmethod(lambda tk: {"targets": {"mean": 1.0}, "estimates": {"eps": {}, "revenue": {"0y": {}}}})
        one_forward_eps = staticmethod(lambda c, a: c)
    monkeypatch.setattr(loaders, "_api", lambda: Api)
    assert loaders.live_facts("AAPL")["missing"] == ["company ratios"]
    loaders.forget_partial()
    assert loaders.live_facts("AAPL")["missing"] == []
    loaders.forget_partial()
    loaders.live_facts("AAPL")
    assert len(calls) == 2                  # the full answer was kept
    st.cache_data.clear()
