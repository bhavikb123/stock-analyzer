"""The live-data path, using a stand-in that returns data in the same shape Yahoo does.
Run without internet. It can't prove Yahoo is up today: check_data.py does that."""
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stockapp import data
from stockapp.synthetic import fake_market, fake_statements, fake_stock

MARKET = fake_market(seed=5)
INFO = {
    "AAPL": dict(sector="Technology", industry="Consumer Electronics", currency="USD", financialCurrency="USD"),
    "JPM": dict(sector="Financial Services", industry="Banks - Diversified", currency="USD", financialCurrency="USD"),
    "SHOP.TO": dict(sector="Technology", industry="Software - Application", currency="CAD", financialCurrency="USD"),
}
UGLY = {v: k for k, v in {"Total Revenue": "revenue", "Gross Profit": "gross_profit", "Operating Income": "op_income", "EBIT": "ebit",
        "EBITDA": "ebitda", "Interest Expense": "interest", "Pretax Income": "pretax", "Tax Provision": "tax", "Net Income": "net_income",
        "Diluted Average Shares": "diluted_shares", "Total Assets": "assets", "Total Liabilities Net Minority Interest": "liabilities",
        "Total Equity Gross Minority Interest": "total_equity", "Stockholders Equity": "equity", "Total Debt": "debt",
        "Cash And Cash Equivalents": "cash_bs", "Cash Cash Equivalents And Short Term Investments": "cash_inv",
        "Net Income From Continuing Operations": "cf_net_income", "Operating Cash Flow": "cfo", "Capital Expenditure": "capex",
        "Stock Based Compensation": "sbc", "Changes In Cash": "cash_change", "Beginning Cash Position": "cash_begin",
        "End Cash Position": "cash_end", "Repurchase Of Capital Stock": "buybacks", "Common Stock Dividend Paid": "div_paid",
        "Cash Dividends Paid": "div_all"}.items()}


class FakeTicker:
    def __init__(self, tk):
        self.tk, self.k = tk, sum(map(ord, tk))

    def _px(self):
        if self.tk == "BAD":
            return pd.Series(dtype=float)
        return MARKET if self.tk in ("SPY", "XIC.TO") else fake_stock(MARKET, self.k, 1.1)[0]

    def history(self, period="10y", auto_adjust=True):
        if self.tk == "^TNX":
            s = pd.Series(4.1, index=MARKET.index)
        elif self.tk.endswith("=X"):
            s = pd.Series(1.38, index=MARKET.index[-5:])
        else:
            s = self._px()
        df = pd.DataFrame({"Close": s, "Dividends": 0.0})
        if self.tk == "JPM":                                      # pays every quarter, plus one special
            df.loc[df.index[40::63], "Dividends"] = 1.5
            df.loc[df.index[-30], "Dividends"] = 9.0
        if len(df):
            df.index = df.index.tz_localize("America/New_York")
        return df

    def _st(self):
        s = fake_statements(self.k).iloc[:, ::-1]                 # Yahoo lists newest first
        if self.tk == "JPM":                                      # banks lack these rows
            s = s.drop(["gross_profit", "op_income", "ebit", "ebitda", "div_paid"])
        return s.rename(index=UGLY)

    def _part(self, a):
        s = self._st()
        return s.loc[[i for i in s.index if {v: k for k, v in UGLY.items()}.get(i) in a]]

    income_stmt = property(lambda self: self._part(data._IS))
    balance_sheet = property(lambda self: self._part(data._BS))

    @property
    def cashflow(self):
        s = self._part([k for k in data.ROWS if k not in data._IS + data._BS])
        s[pd.Timestamp("2021-12-31")] = np.nan                    # Yahoo often adds an empty old year
        return s

    @property
    def info(self):
        p = float(self._px().iloc[-1])
        d = dict(longName=f"{self.tk} Inc.", currentPrice=p, marketCap=p * 1.5e9, impliedSharesOutstanding=1.5e9, trailingEps=p / 20,
                 forwardEps=p / 18, trailingPE=20.0, forwardPE="Infinity", profitMargins=0.2, revenueGrowth=0.08, dividendRate=None,
                 operatingMargins=0.25, grossMargins=0.5, exchange="NMS")
        return d | INFO.get(self.tk, INFO["AAPL"])

    def get_earnings_dates(self, limit=50):
        e = fake_stock(MARKET, self.k)[1]
        df = pd.DataFrame({"EPS Estimate": e["eps_estimate"], "Reported EPS": e["eps_reported"], "Surprise(%)": e["surprise_pct"]})
        df.index = (df.index + pd.Timedelta(hours=16, minutes=5)).tz_localize("America/New_York")
        return df.iloc[::-1]

    recommendations_summary = property(lambda self: pd.DataFrame({"period": ["0m", "-1m"], "strongBuy": [5, 4], "buy": [9, 9], "hold": [4, 5], "sell": [1, 1], "strongSell": [0, 0]}))
    analyst_price_targets = property(lambda self: {"current": 1.0, "low": 80.0, "mean": 110.0, "median": 112.0, "high": 150.0})
    earnings_estimate = property(lambda self: pd.DataFrame({"avg": [1.5, 1.6, 7.0, 7.7], "low": [1.4, 1.5, 6.5, 7.0], "high": [1.6, 1.7, 7.4, 8.4], "growth": [.05, .06, .07, .10]}, index=["0q", "+1q", "0y", "+1y"]))
    upgrades_downgrades = property(lambda self: pd.DataFrame({"Firm": ["Some Bank"], "ToGrade": ["Buy"], "FromGrade": ["Hold"], "Action": ["up"],
                                                              "currentPriceTarget": [260.0], "priorPriceTarget": [230.0]}, index=pd.DatetimeIndex(["2026-12-01"], name="GradeDate")))
    revenue_estimate = property(lambda self: pd.DataFrame({"growth": [.05, .06, .07, .09], "numberOfAnalysts": [20] * 4}, index=["0q", "+1q", "0y", "+1y"]))


@pytest.fixture
def yahoo(monkeypatch):
    monkeypatch.setattr(data.yf, "Ticker", FakeTicker)

    def download(tks, **kw):
        return pd.concat({t: FakeTicker(t).history() for t in tks if t != "GE"}, axis=1)   # one ticker fails in bulk
    monkeypatch.setattr(data.yf, "download", download)
    monkeypatch.setattr(data.yf, "screen", lambda *a, **k: {"quotes": [
        {"symbol": tk, "longName": f"{tk} Inc.", "marketCap": 9e12 - i * 1e10, "quoteType": "EQUITY"} for i, tk in enumerate(["AAPL", "SHOP.TO", "JPM", *(f"X{j}" for j in range(60))])]})
    boc = {"observations": [{"d": f"{d:%Y-%m-%d}", "BD.CDN.10YR.DQ.YLD": {"v": "3.40"}} for d in MARKET.index] + [{"d": "2026-12-25"}]}
    monkeypatch.setattr(data.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(boc).encode()))


def test_after_close_earnings_count_from_the_next_day():
    df = pd.DataFrame({"EPS Estimate": [1, 1, 1], "Reported EPS": [1, 1, 1], "Surprise(%)": [0, 0, 0]},
                      index=pd.DatetimeIndex(["2026-07-30 16:05", "2026-07-28 07:00", "2026-07-31 16:30"]).tz_localize("America/New_York"))
    assert list(data.tidy_earnings(df).index) == [pd.Timestamp("2026-07-28"), pd.Timestamp("2026-07-31"), pd.Timestamp("2026-08-03")]


def test_parsing(yahoo):
    c = data.get_company("AAPL")
    assert c["pe_fwd"] == pytest.approx(c["price"] / c["eps_fwd"]) and np.isnan(c["div_yield"]) and c["shares"] == 1.5e9
    s = data.get_statements("AAPL")
    assert s.shape[1] == 4 and s.columns.is_monotonic_increasing
    assert data.get_rates(True).iloc[-1] == pytest.approx(0.034) and data.get_rates(False).iloc[-1] == pytest.approx(0.041)
    many = data.get_many_prices(["AAPL", "GE", "BAD"])
    assert set(many) == {"AAPL", "GE"} and many["GE"].index.tz is None


@pytest.mark.parametrize("ticker", ["AAPL", "JPM", "SHOP.TO"])
def test_every_page_runs_on_live_shaped_data(yahoo, ticker):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = ticker           # the same way a shared link works
    at.run()
    for page in ("summary", "scorecard", "financials", "valuation", "dividends", "forecast", "track_record", "learn"):
        at.switch_page(f"views/{page}.py").run()
        assert not at.exception, (page, at.exception[0].message, at.exception[0].stack_trace[-6:])
        assert not at.error, (page, at.error[0].value)
        if page != "learn":
            assert at.session_state["_stock"].ticker == ticker
        if page == "valuation" and ticker == "SHOP.TO":
            assert any("1.3800" in x.proto.body and "USD to CAD" in x.proto.body for x in at.get("html"))
        if page == "dividends":
            words = " ".join(x.proto.body for x in at.get("html"))
            assert ("$6.00 a year" in words and "dividend yield" in words) if ticker == "JPM" else "doesn't pay a dividend" in words
            assert any("special dividend of \\$9.00" in x.value for x in at.caption) == (ticker == "JPM")
        if page == "summary":
            assert any("#1 on US exchanges" in x.proto.body for x in at.get("html")) == (ticker == "AAPL")
        if page == "scorecard" and ticker == "AAPL":
            next(b for b in at.button if b.label == "Rank them").click().run()
            assert not at.exception and any("ranks" in m.value for m in at.markdown)


def test_a_failed_download_is_explained_not_dumped(yahoo):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = "BAD"
    at.run()
    assert not at.exception and "Couldn't load BAD" in at.error[0].value


@pytest.mark.parametrize("ticker", ["AAPL", "JPM", "SHOP.TO"])
def test_each_page_explains_its_own_formula(yahoo, ticker):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = ticker
    at.run()
    for page, formulas in (("forecast", 4), ("valuation", 1 if ticker == "JPM" else 4), ("scorecard", 0)):
        at.switch_page(f"views/{page}.py").run()
        assert not at.exception, (page, at.exception[0].message)
        titles = [e.label for e in at.expander] + [m.value for m in at.subheader] + [m.value for m in at.markdown]
        assert any("How this is calculated" in x for x in titles), page
        assert len(at.latex) == formulas, page


def test_a_style_sets_the_weights_and_explains_itself(yahoo):
    from stockapp import scorecard
    from streamlit.testing.v1 import AppTest
    assert set(scorecard.STYLE_NOTES) == set(scorecard.STYLES)
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = "AAPL"
    at.run()
    at.switch_page("views/scorecard.py").run()
    button = next(b for b in at.button if b.label == "Income")
    assert button.help == scorecard.STYLE_NOTES["Income"]
    button.click().run()
    assert next(x for x in at.slider if x.label == "Income").value == scorecard.STYLES["Income"]["Income"]
    assert any(scorecard.STYLE_NOTES["Income"] in c.value for c in at.caption)


def test_moving_a_method_slider_moves_the_fair_value(yahoo):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = "AAPL"
    at.run()
    at.switch_page("views/valuation.py").run()
    headline = lambda: next(x.proto.body for x in at.get("html") if "fair value is about" in x.proto.body)  # noqa: E731
    before = headline()
    weight = lambda: {x.label: x.value for x in at.slider if x.label in ("DCF", "Peer comparison", "Own P/E history", "Analyst targets")}  # noqa: E731
    assert sum(weight().values()) == 100 and weight()["Analyst targets"] == 0
    next(x for x in at.slider if x.label == "Analyst targets").set_value(15).run()
    assert not at.exception and headline() != before
    assert sum(weight().values()) == 100 and weight()["Analyst targets"] == 15


def test_user_settings_survive_changing_pages(yahoo):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = "AAPL"
    at.run()
    at.switch_page("views/scorecard.py").run()
    next(x for x in at.slider if x.label == "Growth").set_value(9).run()
    at.switch_page("views/forecast.py").run()
    next(x for x in at.slider if x.label == "Past return").set_value(4).run()
    at.switch_page("views/scorecard.py").run()
    assert next(x for x in at.slider if x.label == "Growth").value == 9
    at.switch_page("views/forecast.py").run()
    assert next(x for x in at.slider if x.label == "Past return").value == 4


def test_an_update_replaces_modules_already_in_memory(yahoo, monkeypatch):
    """The hosted app once ran a new page against an old stockapp.data and stopped with an ImportError."""
    from streamlit.testing.v1 import AppTest
    import stockapp.data as current
    monkeypatch.delattr(current, "consensus")                          # what the old version looked like
    monkeypatch.setitem(sys.modules, "stockapp.data", current)
    monkeypatch.setattr(sys, "_stock_analyzer_stamp", 0, raising=False)
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=300)
    at.query_params["ticker"] = "AAPL"
    at.run()
    at.switch_page("views/forecast.py").run()
    assert not at.exception


def test_two_visitors_at_once_do_not_crash_each_other():
    """Info circles are numbered. The numbers must belong to one visitor, not to the whole server."""
    from concurrent.futures import ThreadPoolExecutor
    from streamlit.testing.v1 import AppTest

    def page():
        import time
        import ui
        ui.reset_ids()
        for _ in range(30):
            ui.label("Beta", "beta", heading=True)
            time.sleep(.01)

    def visit(delay):
        import time
        time.sleep(delay)
        return AppTest.from_function(page, default_timeout=60).run()
    with ThreadPoolExecutor(3) as pool:
        for at in pool.map(visit, (0, .1, .2)):
            assert not at.exception, at.exception[0].message


def test_leases_are_not_counted_as_debt():
    """Yahoo's total debt includes them, but operating profit and EBITDA are already after the rent."""
    day = pd.Timestamp("2026-09-30")
    q = pd.DataFrame({day: {"Total Debt": 54.5, "Capital Lease Obligations": 14.7, "Stockholders Equity": 5.0}, day - pd.DateOffset(months=3): {"Total Debt": 50.0, "Capital Lease Obligations": np.nan, "Stockholders Equity": 4.0}})
    new = data.tidy_balance(q)
    assert new["debt"] == pytest.approx(39.8) and new.name == day and "leases" not in new
    assert data.tidy_balance(q.iloc[:, 1:])["debt"] == 50


def test_a_second_listing_uses_the_targets_more_analysts_set(monkeypatch):
    import loaders
    us = {"targets": {"low": 120.0, "mean": 178.0, "high": 220.0}, "n_targets": 50, "currency": "USD"}
    monkeypatch.setattr(loaders, "live_fx", lambda a, b: 1.4)
    monkeypatch.setattr(loaders, "_api", lambda: type("D", (), {"get_company": staticmethod(lambda t: us)}))
    got = loaders._best_targets("SHOP.TO", {"n_targets": 3, "currency": "CAD"})
    assert got["targets"]["mean"] == pytest.approx(178 * 1.4) and got["n_targets"] == 50 and got["targets_on"] == "SHOP"
    assert loaders._best_targets("SHOP.TO", {"n_targets": 60, "currency": "CAD"}) == {"n_targets": 60}
    assert loaders._best_targets("AAPL", {"n_targets": 38, "currency": "USD"}) == {"n_targets": 38}
