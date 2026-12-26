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


def test_forward_eps_covers_the_same_12_months_for_every_company():
    year = 365.25 * 86400
    info = {"currency": "USD", "financialCurrency": "USD", "epsCurrentYear": 8.0, "forwardEps": 12.0, "regularMarketTime": 1e9, "nextFiscalYearEnd": 1e9 + .75 * year}
    assert data.next_12_months(info) == pytest.approx(9.0)                                 # nine months of this year, three of the next
    assert data.next_12_months({**info, "nextFiscalYearEnd": 1e9 + 1e4}) == pytest.approx(12, abs=.01)
    assert data.next_12_months({**info, "financialCurrency": "DKK"}) == 12 == data.next_12_months({**info, "epsCurrentYear": None})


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
    assert "{'" not in w                   # code that should have been filled in
    assert "Volatility" in w and "Beta" in w and "analysts estimate the profit per share" in w and "How an EPS estimate is made" in w and "Consensus rating" in w
    fin = app.switch_page("views/financials.py").run()
    assert not fin.exception
    w = words(fin)
    assert "checks that matter to an owner" in w and "most important ratios" in w and "Beta: how much of that risk comes from the market" in w
    sound = [e for e in fin.expander if e.label.startswith("Is the data sound?")]
    assert len(sound) == 1 and any("prices are fresh" in m.value for m in sound[0].caption)
    paying = next(t for t, c in fake_universe(10)["company"].items() if c["div_yield"] > 0)
    next(x for x in app.selectbox if x.label == "Company").set_value(paying).run()
    div = app.switch_page("views/dividends.py").run()
    assert not div.exception and "Growth after inflation" in words(div) and "keep up with inflation" in words(div)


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
        sound_ratios = staticmethod(lambda c, s, fx: c)
        get_earnings = staticmethod(lambda tk: None)
        get_analyst = staticmethod(lambda tk: {"targets": {"mean": 1.0}, "estimates": {"eps": {}, "revenue": {"0y": {}}}})
    monkeypatch.setattr(loaders, "_api", lambda: Api)
    assert loaders.live_facts("AAPL")["missing"] == ["company ratios"]
    loaders.forget_partial()
    assert loaders.live_facts("AAPL")["missing"] == []
    loaders.forget_partial()
    loaders.live_facts("AAPL")
    assert len(calls) == 2                  # the full answer was kept
    st.cache_data.clear()


def test_ev_ebitda_never_mixes_two_currencies():
    c = {"market_cap": 520e9, "ebitda": 16e9, "total_debt": 2e9, "total_cash": 12e9, "ev_ebitda": 1767.8, "pb": 1154.0, "ps": 13.0}
    got = data.one_currency(c, 1.2)
    assert got["ev_ebitda"] == pytest.approx((520 - 12) / 19.2) and np.isnan(got["pb"])
    assert np.isnan(data.one_currency(c, float("nan"))["ev_ebitda"])                     # no exchange rate: no number


def test_long_term_investments_are_named_next_to_debt():
    s = fake_statements(3)
    s.loc["debt"], s.loc["cash_inv"] = s.loc["ebitda"], s.loc["ebitda"] * .5
    say = lambda: next(c for c in fundamentals.statement_checks(s) if c["name"] == "Debt")["text"]  # noqa: E731
    s.loc["investments"] = s.loc["debt"] * .8
    assert "long-term investments worth 80% of that debt" in say()
    s.loc["investments"] = float("nan")
    assert "long-term" not in say()


def test_learn_starts_with_a_few_terms(app):
    at = app.switch_page("views/learn.py").run()
    assert not at.exception and at.expander[0].label.startswith("Start here") and len(at.expander[0].markdown) == 8
    at.text_input[0].set_value("beta").run()
    assert not any(e.label.startswith("Start here") for e in at.expander)


def test_a_ratio_that_cannot_be_right_is_rebuilt_from_the_accounts():
    from stockapp import data
    from stockapp.synthetic import fake_universe
    u = fake_universe(10)
    s, c = u["statements"]["DEMO01"], u["company"]["DEMO01"]
    fine = data.sound_ratios(c, s)
    assert fine["fixed"] == [] and fine["pb"] == c["pb"]
    wrong = data.sound_ratios({**c, "pb": c["pb"] / 1500}, s)               # Berkshire: a B share over the book value of an A share
    assert wrong["pb"] == pytest.approx(c["market_cap"] / (s.loc["equity"].iloc[-1] - np.nan_to_num(s.loc["preferred"].iloc[-1])))
    assert "price to book" in wrong["fixed"][0]


def test_summary_says_when_settings_are_the_users_own_and_can_reset_them(app):
    assert "using your own settings" not in words(app)
    for k, v in {"w_Value": 0, "w_Growth": 30, "f_recent": 100, "f_year": 0, "f_typical": 0}.items():
        app.session_state[f"keep_{k}"] = app.session_state[f"saved_{k}"] = v
    app.run()
    w = words(app)
    assert not app.exception and "using your own settings" in w and "score and forecast" in w and "balanced" in w and "default formula" in w
    next(b for b in app.button if b.label == "Reset to default").click().run()
    assert not app.exception and "using your own settings" not in words(app)
