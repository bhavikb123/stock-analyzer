"""Company facts worked out from the accounts when Yahoo refuses its summary."""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stockapp import backup, data
from stockapp.tickers import CROSS_LISTED, TOP_50

Q = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"])
PROFILE = {"name": "Test", "sector": "Technology", "industry": "Software", "currency": "USD", "report_currency": "USD"}


def facts(profile=PROFILE, price=50.0, fx=1.0, paid=(), quarters=None):
    year = pd.DataFrame({Q[0]: {"Total Revenue": 400., "Gross Profit": 200., "Operating Income": 100., "Reconciled Depreciation": 20., "Net Income": 80., "Diluted EPS": 4.}})
    q = quarters if quarters is not None else pd.DataFrame({d: {"Total Revenue": r, "Operating Income": o} for d, r, o in zip(Q, (110., 100., 100., 90., 88.), (33., 25., 22., 20., 20.))})
    b = pd.DataFrame({d: {"Ordinary Shares Number": 20., "Stockholders Equity": e, "Total Debt": 50., "Cash And Cash Equivalents": 30.} for d, e in zip(Q, (200., 195., 190., 185., 180.))})
    return backup.company(profile, "T", {"currency": "USD"}, price, year, q[sorted(q.columns)], b, pd.Series({pd.Timestamp(d): v for d, v in paid}, dtype=float), fx)


def test_the_basics_by_hand():
    c = facts()
    assert c["market_cap"] == 1000 and c["pe"] == 12.5 and c["ps"] == 2.5 and c["pb"] == 5
    assert c["ev"] == 1020 and c["ebitda"] == 120 and c["ev_ebitda"] == 8.5
    assert c["op_margin"] == pytest.approx(.3) and c["net_margin"] == .2 and c["rev_growth"] == pytest.approx(.25)
    assert c["roe"] == pytest.approx(80 / 190)
    assert math.isnan(c["eps_fwd"]) and c["targets"] == {} and c["backup"] == Q[0]


def test_it_has_every_field_the_pages_expect():
    assert set(data.parse_info("T", {"currentPrice": 1.0})) | {"growth_next", "backup"} == set(facts())


def test_a_share_that_is_a_slice_of_another_one():
    c = facts(PROFILE | {"shares_x": 1500}, price=50.0)
    assert c["shares"] == 30_000 and c["eps"] == pytest.approx(80 / 30_000)


def test_profit_in_another_currency():
    c = facts(PROFILE | {"report_currency": "CAD"}, fx=.5)
    assert c["eps"] == 2 and c["pe"] == 25 and c["ps"] == 5


def test_a_quarter_yahoo_has_not_filled_in_yet():
    q = pd.DataFrame({d: {"Total Revenue": r, "Operating Income": o} for d, r, o in zip(Q, (110., 100., 100., 90., 88.), (np.nan, 25., 22., 20., 20.))})
    assert facts(quarters=q)["op_margin"] == .25


def test_a_special_dividend_is_left_out():
    paid = [("2025-12-15", 15.), ("2026-01-30", 1.), ("2026-04-30", 1.), ("2026-07-30", 1.), ("2026-10-30", 1.)]
    assert facts(paid=paid)["div_yield"] == pytest.approx(4 / 50)
    assert math.isnan(facts()["div_yield"])


def test_an_insurers_revenue_growth_is_not_shown():
    c = facts(PROFILE | {"industry": "Insurance - Life"})
    assert math.isnan(c["rev_growth"]) and math.isnan(c["net_margin"])


def test_every_listed_company_has_a_profile():
    p = json.loads((Path(backup.__file__).parent / "profiles.json").read_text(encoding="utf-8"))
    for t in (*TOP_50, *CROSS_LISTED):
        assert p[t]["industry"] and p[t]["report_currency"] and "no_backup" not in p[t], t


def test_an_unknown_company_gets_no_backup():
    assert backup.get_company("NOT-LISTED", lambda a, b: 1.0) is None


def test_yahoos_own_summary_wins(monkeypatch):
    monkeypatch.setattr(data, "_summary", lambda tk: {"ticker": tk, "industry": "Phones"})
    monkeypatch.setattr(backup, "get_company", lambda *a: pytest.fail("not needed"))
    assert data.get_company("AAPL") == {"ticker": "AAPL", "industry": "Phones"}


def test_a_summary_without_an_industry_gets_ours(monkeypatch):
    monkeypatch.setattr(data, "_summary", lambda tk: {"ticker": tk, "industry": "", "sector": ""})
    assert "Bank" in data.get_company("JPM")["industry"]


def test_the_page_says_the_figures_are_not_live():
    import loaders
    s = type("S", (), {"company": facts(), "name": "Test", "missing": ["analyst estimates"]})()
    note = loaders.what_is_missing(s)
    assert "isn't live company data, because Yahoo Finance isn't sending it" in note and "Sep 30, 2026" in note and "Prices still update as usual" in note
    s.company = {"ticker": "T"}
    assert "live company data" not in loaders.what_is_missing(s)
