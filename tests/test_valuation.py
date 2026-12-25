"""The version 5 valuation: weights by kind of company, the peers, and the three-way reverse DCF."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from stockapp import dcf, peers
from stockapp.tickers import PEERS, TOP_50

BASE = dcf.DCFInputs(revenue=1000, growth=0.05, margin_now=0.3, margin_target=0.3, wacc=0.09, terminal_growth=0.04,
                     tax=0.2, sales_to_capital=3, terminal_roic=0.20, debt=200, cash=100, minority=0, shares=100)


def statements(growth, margin, end="2025-12-31"):
    ends = [pd.Timestamp(end) - pd.DateOffset(years=k) for k in (3, 2, 1, 0)]
    return pd.DataFrame({d: {"revenue": 1e11 * (1 + growth) ** k, "op_income": margin * 1e11 * (1 + growth) ** k, "pretax": 2e10, "tax": 4e9, "debt": 1e10, "cash_inv": 5e9,
                             "equity": 6e10, "goodwill": 0.0, "minority": 0.0, "preferred": 0.0, "interest": 5e8} for k, d in enumerate(ends)})


# ---- weights

def test_every_kind_of_company_starts_at_100_percent_with_no_weight_on_opinions():
    for _, w in peers.KINDS.values():
        assert sum(w.values()) == 100 and w["Analyst targets"] == 0


@pytest.mark.parametrize("bank, growth, margin, kind", [(False, .03, .10, "steady"), (False, .20, .10, "fast"), (False, .03, .35, "fast"), (True, .20, .35, "bank")])
def test_kind_of_company(bank, growth, margin, kind):
    k, g, m = peers.kind(bank, statements(growth, margin))
    assert k == kind and g == pytest.approx(growth, abs=1e-6) and m == pytest.approx(margin)


def test_kind_without_statements_is_steady():
    k, g, m = peers.kind(False, None)
    assert k == "steady" and np.isnan(g) and np.isnan(m)


# ---- peers

def test_every_company_has_two_or_three_peers_and_never_itself():
    assert set(TOP_50) <= set(PEERS)
    for t, p in PEERS.items():
        assert 2 <= len(p) <= 3 and len(set(p)) == len(p) and t not in p
    assert not {"DELL", "HPQ"} & set(PEERS["AAPL"])


def company(**kw):
    return {"industry": "Chips", "market_cap": 100e9, "rev_growth": .10, "op_margin": .30} | kw


def test_alike_uses_the_same_four_checks_with_the_same_limits():
    me = company()
    assert list(peers.alike(me, company())) == list(peers.ALIKE)
    assert all(peers.alike(me, company()).values())
    assert peers.alike(me, company(market_cap=501e9))["Size"] is False and peers.alike(me, company(market_cap=21e9))["Size"] is True
    assert peers.alike(me, company(rev_growth=.21))["Growth"] is False and peers.alike(me, company(op_margin=.21))["Margin"] is True
    assert peers.alike(me, company(rev_growth=float("nan")))["Growth"] is None
    assert not peers.alike(company(industry=""), company(industry=""))["Business"]
    # A foreign peer is compared in the same currency
    assert peers.alike(me, company(market_cap=9e12, cap_common=90e9))["Size"] is True


# ---- DCF

def test_time_since_the_annual_report_counts():
    """A year later the same company is worth one year's return more, less the cash it already paid out."""
    now, later = dcf.value(BASE)["enterprise"], dcf.value(replace(BASE, age=1.0))["enterprise"]
    paid = dcf.project(BASE)["Free cash flow"].iloc[0]
    assert later == pytest.approx(now * 1.09 - paid * 1.09 ** .5, rel=1e-9)
    vals = [dcf.value(replace(BASE, age=a))["per_share"] for a in (0, .25, .5, .75, 1)]
    assert vals == sorted(vals)


def test_defaults_use_the_report_date_and_what_companies_really_earned():
    co = {"market_cap": 500e9, "shares": 1e9}
    go = lambda m, asof=None, ke=.10: dcf.default_inputs(statements(.05, m), co, ke, .045, .06, 1.0, asof)[0]  # noqa: E731
    assert go(.10).terminal_roic == pytest.approx(.15) and go(.30).terminal_roic == pytest.approx(.20)
    risky = go(.10, ke=.16)
    assert risky.terminal_roic == pytest.approx(risky.wacc + .03)                    # never below the cost of the money
    assert go(.10).age == 0 and go(.10, pd.Timestamp("2026-07-01")).age == pytest.approx(.5, abs=.01)
    assert go(.10, pd.Timestamp("2027-06-01")).age == 1                              # late reports can't make time run past year 1


def test_reverse_dcf_gives_three_answers_that_each_rebuild_the_price():
    price = dcf.value(BASE)["per_share"] * 1.6
    need = dcf.price_needs(BASE, price)
    for k, x in need["alone"].items():
        assert dcf.value(replace(BASE, **{k: x}))["per_share"] == pytest.approx(price, rel=1e-6)
    assert dcf.value(replace(BASE, **need["together"]))["per_share"] == pytest.approx(price, rel=1e-6)
    a, b = need["alone"], need["together"]
    assert BASE.growth < b["growth"] < a["growth"] and BASE.margin_target < b["margin_target"] < a["margin_target"] and a["wacc"] < b["wacc"] < BASE.wacc


def test_reverse_dcf_also_works_when_the_price_is_low():
    need = dcf.price_needs(BASE, dcf.value(BASE)["per_share"] * .7)["together"]
    assert need["growth"] < BASE.growth and need["margin_target"] < BASE.margin_target and need["wacc"] > BASE.wacc


def test_reverse_dcf_says_none_when_nothing_fits():
    assert dcf.price_needs(BASE, 1e9)["alone"] == dict.fromkeys(("growth", "margin_target", "wacc"))
    assert dcf.price_needs(replace(BASE, margin_target=-.1), 50)["together"]["growth"] is None


@settings(max_examples=60, deadline=None)
@given(st.floats(0, .2), st.floats(.03, .5), st.floats(.085, .15), st.floats(0, 1), st.floats(.3, 4))
def test_reverse_dcf_holds_for_any_company(g, m, w, age, k):
    i = replace(BASE, growth=g, margin_now=m, margin_target=m, wacc=w, age=age, debt=0)
    price = dcf.value(i)["per_share"] * k
    need = dcf.price_needs(i, price)["together"]
    if need["growth"] is not None:
        assert dcf.value(replace(i, **need))["per_share"] == pytest.approx(price, rel=1e-5)
