"""The version 5 valuation: the weights, the peers, a stock's own usual P/E, and the three-way reverse DCF."""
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
                             "equity": 6e10, "goodwill": 0.0, "minority": 0.0, "preferred": 0.0, "interest": 5e8, "ni_common": 1e10} for k, d in enumerate(ends)})


# ---- weights

def test_starting_weights_follow_the_study():
    """How often analysts use each method, scaled to 100% in steps of 5, with no weight on opinions."""
    from stockapp.weights import round_100
    total = sum(peers.USED.values())
    raw = [20 * v / total for v in peers.USED.values()]
    steps = [int(x) for x in raw]
    for k in sorted(range(3), key=lambda k: raw[k] - steps[k], reverse=True)[:20 - sum(steps)]:
        steps[k] += 1
    assert [peers.START[k] for k in peers.USED] == [5 * n for n in steps] == [20, 45, 35]
    assert sum(peers.START.values()) == 100 and peers.START["Analyst targets"] == 0 and round_100(peers.START) == peers.START


def quarters(eps):
    return pd.DataFrame({"eps_reported": eps}, index=pd.bdate_range("2018-01-15", periods=len(eps), freq="91D"))


def test_own_history_is_the_usual_pe_times_the_latest_profit():
    days = pd.bdate_range("2018-01-02", "2026-06-30")
    h = peers.own_history(quarters([1.0] * 33), pd.Series(80.0, index=days))
    assert h["usual"] == pytest.approx(20) and h["value"] == pytest.approx(80) and h["now"] == pytest.approx(20) and h["eps"] == 4
    # The price doubles today: the usual P/E hardly moves, so the value stays where it was
    jump = pd.Series(80.0, index=days)
    jump.iloc[-5:] = 160.0
    h = peers.own_history(quarters([1.0] * 33), jump)
    assert h["value"] == pytest.approx(80) and h["now"] == pytest.approx(40)


def test_own_history_never_uses_a_profit_before_it_was_reported():
    days = pd.bdate_range("2018-01-02", "2026-06-30")
    e = quarters([1.0] * 33)
    e.loc[pd.Timestamp("2026-07-20")] = 50.0
    assert peers.own_history(e, pd.Series(80.0, index=days))["eps"] == 4


@pytest.mark.parametrize("eps", [[1.0] * 8, [-1.0] * 33, [1.0] * 32 + [-9.0], [.01] * 33])
def test_no_own_history_without_enough_steady_profit(eps):
    assert peers.own_history(quarters(eps), pd.Series(80.0, index=pd.bdate_range("2018-01-02", "2026-06-30"))) is None


def test_a_year_far_from_normal_is_noticed():
    assert peers.odd_year(3.12, 8.86) and peers.odd_year(10, 4) and not peers.odd_year(8.97, 9.70) and not peers.odd_year(3, float("nan"))


def test_no_own_history_when_profit_is_in_another_currency():
    from types import SimpleNamespace

    import loaders
    assert loaders.own_history(SimpleNamespace(company={"report_currency": "USD"}, cur="CAD")) is None


def test_what_each_method_needs_is_checked_for_the_company():
    steady = statements(.03, .10)
    yes = peers.fits(False, steady, .04, ["B"])
    assert all(good for good, _ in yes.values()) and yes["Peer multiples"][1] == "B is a close match"
    slower = peers.fits(False, statements(.114, .05), .02, [])        # UnitedHealth, December 2026: grew 11% a year, 2% expected
    assert not any(good for good, _ in slower.values()) and "sales grew 11% a year, but analysts expect 2%" in slower["Own history"][1]
    assert peers.fits(False, steady, .04, [], hard=True)["Cash flow model"][0] is False
    assert peers.fits(False, None, float("nan"), [])["Own history"][0] is None
    fell = peers.fits(False, steady, .04, [], own={"usual": 31.4, "now": 8.8})["Own history"]      # Salesforce, December 2026
    assert fell[0] is False and "9x its profit now, against 31x usually" in fell[1]
    assert "return on equity" in peers.fits(True, steady, .04, [])["Cash flow model"][1]


def test_a_very_different_size_counts_once_at_most():
    me = {"ticker": "A", "industry": "Shops", "market_cap": 467e9, "growth_next": .08, "op_margin": .04}
    near, tiny = {**me, "ticker": "B", "market_cap": 300e9}, {**me, "ticker": "C", "market_cap": 12e9}
    assert (peers.votes(me, near), peers.ticks(me, tiny), peers.votes(me, tiny)) == (4, 3, 1)


def test_bank_model_counts_the_time_since_the_report():
    now, later = (dcf.excess_return_value(100, .12, .4, .10, age=a) for a in (0, 1))
    assert now["since"] == 0 and now["per_share"] == pytest.approx(100 + now["excess"])
    assert later["per_share"] == pytest.approx(now["per_share"] * 1.10 - 100 * .12 * .4)


def test_return_on_equity_is_for_ordinary_shareholders():
    from stockapp.fundamentals import roe
    s = pd.DataFrame({"a": {"net_income": 10., "ni_common": 9., "equity": 100., "preferred": 10.}, "b": {"net_income": 12., "ni_common": 11., "equity": 120., "preferred": 10.}})
    assert roe(s) == pytest.approx(11 / 100)


# ---- peers

def test_every_company_has_a_few_peers_and_never_itself():
    assert set(TOP_50) <= set(PEERS)
    for t, p in PEERS.items():
        assert 2 <= len(p) <= 4 and len(set(p)) == len(p) and t not in p
    assert not {"DELL", "HPQ"} & set(PEERS["AAPL"])


def test_every_peer_has_a_reason_and_every_company_a_source():
    from stockapp.tickers import RESEARCH
    for t, r in RESEARCH.items():
        assert r["url"].startswith("https://") and r["source"]
        for p in r["peers"]:
            assert p["in"] and p["why"].endswith(".") and isinstance(p["named"], bool)
            assert peers.rivalry({"ticker": t}, {"ticker": p["t"]}) == p["in"]


def test_the_peer_value_is_the_average_of_two_price_tags():
    """Net debt of 50 on a company worth 100: at half its own EV/EBITDA the whole business is worth 75, so the shares are worth 25."""
    me = company(ticker="ME", price=10.0, market_cap=100.0, ev=150.0, ev_ebitda=15.0, eps=1.0, eps_fwd=1.0)
    typ = pd.Series({"P/E": 99.0, "Forward P/E": 20.0, "EV/EBITDA": 7.5})
    assert peers.implied_prices(me, typ) == pytest.approx({"Forward P/E": 20, "EV/EBITDA": 2.5}) and peers.peer_value(me, typ) == pytest.approx(11.25)
    assert peers.implied_prices(me | {"industry": "Banks - Regional"}, typ) == {"Forward P/E": 20}                      # debt is a bank's raw material
    assert list(peers.implied_prices(me, pd.Series({**typ, "EV/EBITDA": 4.0}))) == ["Forward P/E"]                      # the debt alone is more than that
    assert list(peers.implied_prices(me | {"eps": -1.0, "eps_fwd": -1.0}, typ)) == ["EV/EBITDA"]
    assert np.isnan(peers.peer_value(me | {"ev": float("nan"), "eps": -1.0, "eps_fwd": -1.0}, typ))


def company(**kw):
    return {"industry": "Chips", "market_cap": 100e9, "growth_next": .10, "op_margin": .30} | kw


def test_a_close_match_needs_three_ticks_and_a_size_that_is_not_far_off():
    me = company()
    assert peers.is_close(me, company(market_cap=400e9)) and peers.is_close(me, company(market_cap=21e9))
    assert not peers.is_close(me, company(market_cap=600e9)) and not peers.is_close(me, company(market_cap=5e9))     # Ford isn't Tesla
    assert not peers.is_close(me, company(market_cap=400e9, growth_next=float("nan")))


def test_a_very_different_margin_or_business_is_never_a_close_match():
    visa, amex = company(op_margin=.66), company(op_margin=.19)
    assert peers.ticks(visa, amex) == 3 and peers.votes(visa, amex) == 1 and not peers.is_close(visa, amex)
    disney, spotify = company(ticker="DIS"), company(ticker="SPOT", industry="Internet")
    assert peers.ticks(disney, spotify) == 3 and not peers.is_close(disney, spotify)


def test_direct_rivals_from_another_industry_count_as_the_same_business():
    apple, google = company(ticker="AAPL", industry="Consumer Electronics"), company(ticker="GOOGL", industry="Internet")
    assert peers.alike(apple, google)["Business"] and peers.alike(google, apple)["Business"] and peers.rivalry(apple, google) == "phones and app stores"
    assert not peers.alike(apple, company(ticker="XOM", industry="Oil"))["Business"]


def table(mine, theirs):
    base = {"name": "x", "pe": 20.0, "pe_fwd": 15.0, "ev_ebitda": 10.0, "gross_margin": .5, "net_margin": .2}
    return peers.peer_table(company(ticker="ME", **base) | mine, [company(ticker=t, **base) | theirs for t in "ABC"])


def test_banks_are_described_by_return_on_equity_and_never_by_margin():
    read = lambda df, bank=False: " ".join(peers.reading(df, peers.typical(df, dict.fromkeys("ABC", 1)), bank))  # noqa: E731
    text = read(table({"roe": .16, "op_margin": .45}, {"roe": .10, "op_margin": .30}), True)
    assert "It earns **6 cents more** a year" in text and "return on equity" in text and "margin" not in text
    assert "It keeps **15 cents more** of each" in read(table({"op_margin": .45}, {"op_margin": .30}))


def test_about_the_same_is_not_called_worse():
    """Costco grew faster than its peers and kept as much of each sale, but was told it was worse on margin."""
    read = lambda mine, theirs: " ".join(peers.reading(df := table(mine, theirs), peers.typical(df, dict.fromkeys("ABC", 1))))  # noqa: E731
    text = read({"growth_next": .14, "pe_fwd": 30.0}, {"growth_next": .10})
    assert "about as much" in text and "So buyers pay more, which fits its faster growth." in text and "worse" not in text
    assert "pay less even though it has faster growth. Something else" in read({"growth_next": .14, "pe_fwd": 10.0}, {"growth_next": .10})
    assert "So buyers" not in read({"pe_fwd": 30.0}, {})


def test_the_most_alike_peers_count_for_the_most():
    df = table({}, {})
    df.loc[["A", "B", "C"], "Forward P/E"] = [10.0, 20.0, 40.0]
    assert peers.counts(df, {"A": 3, "B": 1, "C": 0}).tolist() == [.75, .25, 0]
    assert peers.typical(df, {"A": 3, "B": 1, "C": 0})["Forward P/E"] == pytest.approx(12.5)
    # A company that isn't alike at all never sets the value, and neither does a single one
    assert np.isnan(peers.typical(df, dict.fromkeys("ABC", 0))["Forward P/E"]) and np.isnan(peers.typical(df, {"A": 0, "B": 3, "C": 0})["Forward P/E"])
    df.loc["A", "Forward P/E"] = 400.0                                                              # hardly any profit: left out
    assert peers.typical(df, {"A": 3, "B": 1, "C": 1})["Forward P/E"] == pytest.approx(30)
    df.loc[["B", "C"], "Forward P/E"] = np.nan
    assert np.isnan(peers.typical(df, {"A": 3, "B": 1, "C": 1})["Forward P/E"])


def test_it_says_what_keeps_the_closest_peer_from_matching():
    me = company(ticker="ME")
    assert peers.why_not_close(me, [company(ticker="B", market_cap=900e9), company(ticker="C", market_cap=900e9, industry="Oil", growth_next=.5)]) == "Even its closest peer, B, is about 9 times bigger."
    assert peers.why_not_close(me, [company(ticker="B", market_cap=900e9, op_margin=.1)]) == "Even its closest peer, B, differs in size and profit margin."


def test_banks_are_compared_on_return_on_equity():
    bank = company(industry="Banks - Diversified", roe=.16, op_margin=.45)
    assert peers.alike(bank, {**bank, "roe": .15, "op_margin": .30})["Margin"] and not peers.alike(bank, {**bank, "roe": .10})["Margin"]


def test_alike_uses_the_same_four_checks_with_the_same_limits():
    me = company()
    assert list(peers.alike(me, company())) == list(peers.ALIKE)
    assert all(peers.alike(me, company()).values())
    assert peers.alike(me, company(market_cap=201e9))["Size"] is False and peers.alike(me, company(market_cap=51e9))["Size"] is True
    assert peers.alike(me, company(growth_next=.16))["Growth"] is False and peers.alike(me, company(op_margin=.26))["Margin"] is True
    assert peers.alike(me, company(growth_next=float("nan")))["Growth"] is None
    assert not peers.alike(company(industry=""), company(industry=""))["Business"]
    # A foreign peer is compared in the same currency
    assert peers.alike(me, company(market_cap=9e12, cap_common=90e9))["Size"] is True


# ---- DCF

def test_a_jump_that_reverses_takes_sales_and_margin_from_the_same_months():
    """Enbridge, 2026: sales up 41% on energy prices, next year down 14%. The old margin on the new sales doubled its value."""
    s, co = statements(.05, .19), {"market_cap": 500e9, "shares": 1e9, "industry": "Oil & Gas Midstream", "op_margin": .125}
    get = lambda nxt, first: dcf.default_inputs(s, co, .10, .045, nxt, 1.0, this_year={"growth": first, "avg": 0.0})  # noqa: E731
    i, _, notes = get(-.14, .41)
    assert notes["swing"] and i.margin_now == i.margin_target == .125
    for nxt, first in ((.10, .41), (-.14, .05), (float("nan"), .41)):               # real growth, a small move or no forecast: as before
        i, _, notes = get(nxt, first)
        assert not notes["swing"] and i.margin_target == pytest.approx(.19)


def test_every_company_we_name_has_peers_and_its_us_listing_shares_them():
    from stockapp.tickers import CROSS_LISTED, NAMES, PEERS, WIKI
    assert all(2 <= len(PEERS[t]) <= 4 for t in [*NAMES, *(t for t in WIKI if t.endswith(".TO"))])
    assert PEERS["SU"] == PEERS["SU.TO"] and peers.rivalry({"ticker": "SHOP"}, {"ticker": "AMZN"}) == peers.rivalry({"ticker": "SHOP.TO"}, {"ticker": "AMZN"}) == "online selling"
    assert not any(t in PEERS[t] or CROSS_LISTED.get(t) in PEERS[t] for t in PEERS)


def test_long_term_investments_belong_to_the_owners_unless_they_back_insurance():
    s = statements(.05, .30)
    s.loc["investments"] = 8e10
    with_, none = (dcf.default_inputs(x, {"market_cap": 500e9, "shares": 1e9, "industry": k}, .10, .045, .06, 1.0)[0]
                   for x, k in ((s, "Consumer Electronics"), (s, "Healthcare Plans")))
    assert with_.investments == 8e10 and none.investments == 0 == go(statements(.05, .30))[0].investments
    assert dcf.value(with_)["equity"] == pytest.approx(dcf.value(replace(with_, investments=0.0))["equity"] + 8e10)
    price = dcf.value(with_)["per_share"] * 1.3
    assert dcf.value(replace(with_, **dcf.price_needs(with_, price)["together"]))["per_share"] == pytest.approx(price, rel=1e-6)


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
    assert t.loc[0, "Revenue"] == pytest.approx(last * 1.96) and i.growth == pytest.approx(dcf.average_growth(dcf.growth_path(.30, .05)))
    assert t.loc[1, "Revenue"] == pytest.approx(last * 1.96 * 1.30) and list(t.index) == list(range(11))
    none = go(s, this_year=None)[0]
    assert none.first is None and dcf.project(none).loc[0, "Growth"] == none.growth


def test_a_finished_year_without_a_report_starts_from_the_estimates():
    s, year = statements(.05, .30, "2025-10-31"), {"avg": 2.6e11, "growth": .30}
    i, _, n = go(s, pd.Timestamp("2026-12-24"), this_year=year, co={"last_year_end": pd.Timestamp("2026-11-01")})
    assert n["caught_up"] and i.revenue == pytest.approx(2e11) and i.age == pytest.approx(53 / 365.25, abs=.01) and n["year"].year == 2027
    # A calendar year that ends before the company reports isn't finished for Yahoo either
    i, _, n = go(s, pd.Timestamp("2026-11-10"), this_year=year, co={"last_year_end": pd.Timestamp("2025-10-31")})
    assert not n["caught_up"] and i.age == 1 and i.revenue == pytest.approx(float(s.loc["revenue"].iloc[-1]))


def test_growth_fades_to_a_higher_rate_when_the_company_has_proven_it():
    """NVIDIA, December 2026: 71.7% expected after doubling for years. Version 5 used a flat 16%."""
    i, _, n = go(statements(.60, .30), next_year=.717)
    assert n["path"] == pytest.approx([.717, .2714, .18228, .164456, .1608912]) and .27 < i.growth < .30 and n["proven"] == dcf.PROVEN_CAP
    one_good_year = go(statements(.02, .30), next_year=.717)[0]
    assert dcf.growth_in(one_good_year, 5) < .05 < dcf.growth_in(i, 5)
    # The lower one of last year and the last 3 years counts, and a shrinking company has proven nothing
    s = statements(.30, .30)
    s.iloc[0, -1] = s.iloc[0, -2] * 1.10
    assert go(s)[2]["proven"] == pytest.approx(.10) and go(statements(-.10, .30))[2]["proven"] == 0


def test_moving_the_average_growth_keeps_the_shape():
    i = go(statements(.60, .30), next_year=.717)[0]
    p = dcf.project(replace(i, growth=.10))["Growth"].loc[1:5]
    assert np.prod(1 + p) == pytest.approx(1.10 ** 5) and p.is_monotonic_decreasing
    assert dcf.project(i)["Growth"].loc[6] < dcf.project(i)["Growth"].loc[5] and dcf.project(i)["Growth"].loc[10] == pytest.approx(i.terminal_growth)
    price = dcf.value(i)["per_share"] * .6
    assert dcf.value(replace(i, **dcf.price_needs(i, price)["together"]))["per_share"] == pytest.approx(price, rel=1e-6)
    out = dcf.scenarios(i)
    assert out["Bear"]["per_share"] < out["Base"]["per_share"] < out["Bull"]["per_share"]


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


# ---- one scale of trust, for Summary and Valuation

@pytest.mark.parametrize("industry, fair, model, peer, level", [
    ("Chips", 60, 60, 60, "rough"), ("Chips", 90, 50, 110, "shaky"), ("Chips", 55, 50, 58, "shaky"), ("Chips", 190, 185, 195, "shaky"), ("Chips", 16, 15, 17, "none"), ("Chips", 300, 310, 290, "none"),
    ("Banks - Regional", 80, 80, 80, "rough"), ("Banks - Regional", 70, 70, 70, "shaky"), ("Banks - Regional", 60, 60, 60, "none"),     # banks sit closer to their price, so their limits are tighter
    ("Insurance - Diversified", 70, 70, 70, "rough"), ("Insurance - Diversified", 60, 60, 60, "shaky"), ("Insurance - Diversified", 50, 50, 50, "none")])
def test_how_far_to_trust_a_value(monkeypatch, industry, fair, model, peer, level):
    from types import SimpleNamespace

    import loaders
    monkeypatch.setattr(loaders, "has_close_peer", lambda s, standard=False: True)
    monkeypatch.setattr(loaders, "peer_list", lambda s, standard=False: ["B"])
    monkeypatch.setattr(loaders, "peer_prices", lambda s, standard=False: None)
    monkeypatch.setattr(loaders, "mix", lambda: {"Peer multiples": 60})
    monkeypatch.setattr(loaders, "dcf_setup", lambda s: (None, None, {"young": False, "swing": False}))
    monkeypatch.setattr(loaders, "low_rate", lambda s, standard=False: False)
    monkeypatch.setattr(loaders, "dcf_inputs", lambda s, standard=False: SimpleNamespace(margin_now=.2, margin_target=.2))
    s = SimpleNamespace(price=100.0, is_bank=industry != "Chips", company={"industry": industry}, ticker="A")
    got, reasons = loaders.fair_note(s, fair, {"Cash flow model": .4, "Peer multiples": .6}, {"Cash flow model": model, "Peer multiples": peer})
    assert got == level and bool(reasons) == (level != "rough")
    assert loaders.fair_note(s, 90, {"Cash flow model": 1.0}, {"Cash flow model": 90})[0] == "shaky"       # Yahoo sent no peers
    # Leaning on analysts can't make the answer look more trustworthy
    assert loaders.fair_note(s, 100, {"Analyst targets": .6, "Peer multiples": .4}, {"Analyst targets": 100, "Peer multiples": 100})[0] == "opinion"


def test_a_value_far_from_the_price_needs_a_close_peer(monkeypatch):
    from types import SimpleNamespace

    import loaders
    monkeypatch.setattr(loaders, "load_peers", lambda s, t: [])
    monkeypatch.setattr(loaders, "peer_list", lambda s, standard=False: ["B", "C"])
    monkeypatch.setattr(loaders, "mix", lambda: {"Peer multiples": 80})
    monkeypatch.setattr(loaders.comps, "why_not_close", lambda c, p: "")
    s = SimpleNamespace(price=100.0, is_bank=False, company={"industry": "Chips"}, ticker="A")
    for close, fair, level in ((True, 195, "shaky"), (False, 195, "none"), (False, 150, "rough")):
        monkeypatch.setattr(loaders, "has_close_peer", lambda s, standard=False, c=close: c)
        assert loaders.fair_note(s, fair, {"Peer multiples": 1.0}, {"Peer multiples": fair})[0] == level


def test_our_own_settings_set_the_limit_for_trust(monkeypatch):
    """Leaving out a method can bring the value closer to the price, but it adds no evidence."""
    import loaders
    monkeypatch.setattr(loaders, "blended", lambda s, standard=False: ("ours", {}, {}) if standard else None)
    monkeypatch.setattr(loaders, "ok", lambda x: True)
    for mine, ours, own, want in (("rough", "shaky", True, "shaky"), ("shaky", "none", True, "shaky"), ("rough", "rough", True, "rough"), ("shaky", "rough", True, "shaky"), ("rough", "shaky", False, "rough")):
        monkeypatch.setattr(loaders, "own_settings", lambda s, o=own: ["fair value"] if o else [])
        monkeypatch.setattr(loaders, "fair_note", lambda s, fair, share, v, standard=False, a=mine, b=ours: (b if standard else a, ["why"]))
        level, why = loaders.trust(None, 1, {}, {})
        assert level == want and (len(why) == 2) == (own and mine != ours and ours != "rough")


def test_debt_and_cash_come_from_the_newest_quarter():
    day = pd.Timestamp("2026-12-24")
    s = statements(.05, .2, "2026-01-31")
    co = {"market_cap": 500e9, "shares": 1e9, "industry": "Software"}
    new = pd.Series({"debt": 42e9, "cash_inv": 7e9, "equity": 1e9}, name=pd.Timestamp("2026-07-31"))
    old, now = (dcf.default_inputs(s, co, .10, .045, .06, 1.0, day, None, b) for b in (None, new))
    assert (now[0].debt, now[0].cash) == (42e9, 7e9) and now[2]["balance"] == new.name and old[2]["balance"] == s.columns[-1]
    assert now[0].sales_to_capital == old[0].sales_to_capital                                       # that one compares a year's sales with the same report
    assert dcf.default_inputs(s, co, .10, .045, .06, 1.0, day, None, new.rename(pd.Timestamp("2025-07-31")))[0].debt == old[0].debt      # never an older one


def test_a_partner_counts_once_and_a_peer_that_grows_much_faster_is_never_a_close_match():
    from stockapp import peers
    ko, mnst = company(ticker="KO", industry="Drinks"), company(ticker="MNST", industry="Drinks")
    assert peers.ticks(ko, mnst) == 4 and peers.votes(ko, mnst) == 1 and not peers.is_close(ko, mnst)
    assert not peers.is_close(company(growth_next=.05), company(ticker="B", growth_next=.25))


def test_growth_starts_at_next_years_and_the_average_is_kept():
    path = dcf.growth_path(.717, .5)
    assert [round(g, 2) for g in path] == [.72, .27, .18, .16, .16] and dcf.growth_path(.717, 0)[-1] < .05
    assert np.prod([1 + dcf.average_growth(path)] * 5) == pytest.approx(np.prod([1 + g for g in path]))
    assert dcf.happened_before(.717, .4)[1] == 122 and dcf.happened_before(.08, .1) is None
