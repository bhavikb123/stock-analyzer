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


@pytest.mark.parametrize("bank, growth, margin, kind", [(False, .03, .10, "steady"), (False, .20, .10, "fast"), (False, .03, .35, "steady"), (True, .20, .35, "bank")])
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


def test_peers_count_for_less_when_none_is_a_close_match():
    for k, (_, w) in peers.KINDS.items():
        assert peers.start_weights(k, True) == w
        far = peers.start_weights(k, False)
        assert sum(far.values()) == 100 and far["Peer multiples"] == 50 < w["Peer multiples"]
    assert peers.is_close({"Business": True, "Size": False, "Growth": True, "Margin": True})
    assert not peers.is_close({"Business": True, "Size": False, "Growth": None, "Margin": True})


def test_banks_are_compared_on_return_on_equity():
    bank = company(industry="Banks - Diversified", roe=.16, op_margin=.45)
    assert peers.alike(bank, {**bank, "roe": .15, "op_margin": .30})["Margin"] and not peers.alike(bank, {**bank, "roe": .10})["Margin"]


def test_alike_uses_the_same_four_checks_with_the_same_limits():
    me = company()
    assert list(peers.alike(me, company())) == list(peers.ALIKE)
    assert all(peers.alike(me, company()).values())
    assert peers.alike(me, company(market_cap=201e9))["Size"] is False and peers.alike(me, company(market_cap=51e9))["Size"] is True
    assert peers.alike(me, company(rev_growth=.16))["Growth"] is False and peers.alike(me, company(op_margin=.26))["Margin"] is True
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


def go(s, asof=None, **kw):
    co = {"market_cap": 500e9, "shares": 1e9} | kw.pop("co", {})
    return dcf.default_inputs(s, co, .10, .045, kw.pop("next_year", .06), 1.0, asof, kw.pop("this_year", None))


def test_this_year_uses_this_years_estimate_and_later_years_use_next_years():
    s = statements(.05, .30)
    last = float(s.loc["revenue"].iloc[-1])
    i, _, _ = go(s, pd.Timestamp("2026-12-01"), this_year={"avg": last * 1.96, "growth": .96}, next_year=.30)
    t = dcf.project(i)
    assert t.loc[0, "Revenue"] == pytest.approx(last * 1.96) and i.growth == pytest.approx(.30 / 3 + .04 * 2 / 3)
    assert t.loc[1, "Revenue"] == pytest.approx(last * 1.96 * (1 + i.growth)) and list(t.index) == list(range(11))
    none = go(s, this_year=None)[0]
    assert none.first is None and dcf.project(none).loc[0, "Growth"] == none.growth


def test_a_finished_year_without_a_report_starts_from_the_estimates():
    s, year = statements(.05, .30, "2025-10-31"), {"avg": 2.6e11, "growth": .30}
    i, _, n = go(s, pd.Timestamp("2026-12-24"), this_year=year, co={"last_year_end": pd.Timestamp("2026-11-01")})
    assert n["caught_up"] and i.revenue == pytest.approx(2e11) and i.age == pytest.approx(53 / 365.25, abs=.01) and n["year"].year == 2027
    # A calendar year that ends before the company reports isn't finished for Yahoo either
    i, _, n = go(s, pd.Timestamp("2026-11-10"), this_year=year, co={"last_year_end": pd.Timestamp("2025-10-31")})
    assert not n["caught_up"] and i.age == 1 and i.revenue == pytest.approx(float(s.loc["revenue"].iloc[-1]))


def test_very_fast_growth_is_capped_but_the_real_number_is_kept():
    i, _, n = go(statements(.05, .30), next_year=.717)
    assert i.growth == pytest.approx(.40 / 3 + .04 * 2 / 3) and n["near"] == .717


@pytest.mark.parametrize("margins, usual, kept", [((.10, .11, .12), .11, 3), ((.01, .15, .163), .1565, 2), ((-.10, .02, .10), .10, 1), ((.09, .08, .04), .07, 3), ((.10, .05, -.02), .13 / 3, 3)])
def test_usual_margin_leaves_out_years_before_a_big_jump(margins, usual, kept):
    m, n = dcf.usual_margin(pd.Series(margins))
    assert m == pytest.approx(usual) and n == kept


def test_just_profitable():
    assert dcf.just_profitable(pd.Series([-.12, .01, .15, .16]))
    assert not dcf.just_profitable(pd.Series([.02, .06, .11])) and not dcf.just_profitable(pd.Series([.10, -.05]))


def test_defaults_use_the_report_date_and_what_companies_really_earned():
    co = {"market_cap": 500e9, "shares": 1e9}
    start = lambda m, asof=None, ke=.10: dcf.default_inputs(statements(.05, m), co, ke, .045, .06, 1.0, asof)[0]  # noqa: E731
    assert start(.10).terminal_roic == pytest.approx(.15) and start(.30).terminal_roic == pytest.approx(.20)
    risky = start(.10, ke=.16)
    assert risky.terminal_roic == pytest.approx(risky.wacc + .03)                    # never below the cost of the money
    assert start(.10).age == 0 and start(.10, pd.Timestamp("2026-07-01")).age == pytest.approx(.5, abs=.01)
    assert start(.10, pd.Timestamp("2027-06-01")).age == 1                              # late reports can't make time run past the end of the year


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
