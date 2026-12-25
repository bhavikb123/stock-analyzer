"""Version 5 of Summary, Financials and Dividends: volatility and beta, report-day moves, inflation, and the old Method link."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stockapp import fundamentals, model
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
    for bank, most in ((False, 4), (True, 2)):
        shown = [c for c in fundamentals.statement_checks(s, bank, .09) if c["kind"] == fundamentals.MATTERS]
        assert 0 < len(shown) <= most and all(c["why"] for c in shown)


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
