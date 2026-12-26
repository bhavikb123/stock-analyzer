"""Dividend maths on hand-made series, plus the company ranking and description helpers."""
import math

import numpy as np
import pandas as pd
import pytest

from stockapp import data
from stockapp import dividends as dv
from stockapp.synthetic import fake_statements, fake_universe
from stockapp.tickers import CROSS_LISTED, PEERS, TOP_50, WIKI

NOW = pd.Timestamp("2026-12-24")


def pay(amounts: dict[int, float], months=(2, 5, 8, 11), day=10) -> pd.Series:
    """{year: amount of each payment}"""
    return pd.Series({pd.Timestamp(y, m, day): v for y, v in amounts.items() for m in months}, dtype=float)


def test_rate_yield_growth_and_streak():
    a = dv.analyse(pay({y: 1.0 * 1.05 ** (y - 2018) for y in range(2018, 2027)}), 100.0, NOW)
    assert a["times"] == 4 and a["rate"] == pytest.approx(4 * 1.05**8) and a["yield"] == pytest.approx(a["rate"] / 100)
    assert a["growth"] == pytest.approx(.05) and a["span"] == 5 and (a["grew_from"], a["grew_to"]) == (2021, 2026)
    assert a["streak"] == 8 and a["streak_from_start"] and a["cuts"] == [] and not a["next_known"]
    assert abs((a["next_ex"] - pd.Timestamp("2027-02-09")).days) <= 2


def test_a_special_dividend_changes_nothing_but_itself():
    d = pay({y: 1.0 + .1 * (y - 2018) for y in range(2018, 2027)})
    plain, with_special = dv.analyse(d, 100.0, NOW), dv.analyse(pd.concat([d, pd.Series({pd.Timestamp("2026-11-24"): 30.0})]), 100.0, NOW)
    assert with_special["last_special"] == (pd.Timestamp("2026-11-24"), 30.0) and with_special["special"][2026] == 30
    for k in ("rate", "growth", "streak", "cuts", "last_ex"):
        assert with_special[k] == plain[k], k


def test_an_unfinished_year_is_neither_growth_nor_a_cut():
    d = pay({y: 1.0 + .1 * (y - 2018) for y in range(2018, 2027)})
    a = dv.analyse(d[d.index < "2026-06-01"], 100.0, pd.Timestamp("2026-06-01"))
    assert a["cuts"] == [] and a["grew_to"] == 2025 and a["yearly"][2026] == pytest.approx(4 * 1.8)
    # No raise yet this year, but the year isn't over, so the streak stands
    flat = d.copy()
    flat[flat.index.year == 2026] = flat[flat.index.year == 2025].to_numpy()
    assert dv.analyse(flat[flat.index < "2026-06-01"], 100.0, pd.Timestamp("2026-06-01"))["streak"] == 7
    assert dv.analyse(flat, 100.0, NOW)["streak"] == 0


def test_a_payment_that_slips_or_goes_missing_is_not_a_cut():
    d = pay({y: 1.0 for y in range(2018, 2027)})
    slipped = d.rename({pd.Timestamp("2023-11-10"): pd.Timestamp("2024-01-03")})
    missing = d.drop([pd.Timestamp("2024-08-10")])
    for x in (slipped, missing):
        a = dv.analyse(x, 50.0, NOW)
        assert a["cuts"] == [] and a["growth"] == pytest.approx(0) and a["rate"] == 4


def test_cuts_and_pauses_are_found():
    a = dv.analyse(pay({2018: 1, 2019: 1, 2020: 1, 2021: 1, 2022: .6, 2023: .6, 2024: .6, 2025: .6, 2026: .6}), 50.0, NOW)
    assert a["cuts"] == [2022] and a["growth"] < 0
    paused = dv.analyse(pay({2017: 1, 2018: 1, 2019: 1, 2023: .3, 2024: .4, 2025: .5, 2026: .6}), 50.0, NOW)
    assert paused["cuts"] == [2020] and paused["span"] == 3 and paused["grew_from"] == 2023 and paused["streak"] == 3
    assert "It fell in 2020" in dv.verdict(paused, None, False, NOW)[2][0]


def test_changing_from_two_payments_to_four_is_not_a_cut():
    d = pd.concat([pay({y: 1.0 + .1 * (y - 2016) for y in range(2016, 2020)}, months=(4, 10)), pay({y: .75 * 1.1 ** (y - 2020) for y in range(2020, 2027)})])
    a = dv.analyse(d, 100.0, NOW)
    assert a["cuts"] == [] and a["times"] == 4 and a["streak"] >= 6
    # Accenture moved in the middle of 2019: 1.46 in April, then 0.80 in October
    d = pd.concat([pay({2017: 1.27, 2018: 1.40}, months=(4, 10)), pd.Series({pd.Timestamp("2019-04-10"): 1.46, pd.Timestamp("2019-10-10"): .80}),
                   pay({y: .8 * 1.1 ** (y - 2020) for y in range(2020, 2027)}, months=(1, 4, 7, 10))])
    assert dv.analyse(d, 100.0, NOW)["cuts"] == []
    # Disney went from one payment a year to two after December 2014. That year paid 1.15, not 2.30.
    d = pd.concat([pay({2011: .6, 2012: .75, 2013: .86, 2014: 1.15}, months=(12,)), pay({y: .7 for y in range(2015, 2027)}, months=(7, 12))])
    assert dv.analyse(d, 100.0, NOW)["yearly"][2014] == pytest.approx(1.15)


def test_stopped_and_never_paid():
    assert dv.analyse(pay({2022: 1, 2023: 1, 2024: 1}), 50.0, NOW) is None
    assert dv.analyse(pd.Series(dtype=float, index=pd.DatetimeIndex([])), 50.0, NOW) is None


def test_monthly_yearly_and_uneven_payers():
    m = dv.analyse(pay({y: .1 for y in range(2020, 2027)}, months=range(1, 13)), 24.0, NOW)
    assert m["times"] == 12 and m["yield"] == pytest.approx(.05)
    assert dv.analyse(pay({y: 3.0 for y in range(2018, 2027)}, months=(5,)), 60.0, NOW)["rate"] == 3
    uneven = pd.Series({pd.Timestamp(y, mo, 1): v for y in range(2018, 2027) for mo, v in ((3, 1.0), (9, 2.0))})
    a = dv.analyse(uneven, 60.0, NOW)
    assert a["times"] == 2 and a["rate"] == 3 and a["cuts"] == [] and len(a["special"]) == 0


def test_a_cut_in_the_middle_of_a_year_is_reported_once():
    att = pay({2020: .52, 2021: .52, 2022: .278, 2023: .278, 2024: .278, 2025: .278, 2026: .278})
    att.iloc[8] = .52                                                       # the first payment of 2022 came before the cut
    assert dv.analyse(att, 25.0, NOW)["cuts"] == [2022]
    wells = pay({2018: .43, 2019: .51, 2020: .51, 2021: .10, 2022: .25, 2023: .30, 2024: .35, 2025: .40, 2026: .45})
    wells.iloc[10:12], wells.iloc[14:16] = .10, .20                          # cut in August 2020, raised in August 2021
    assert dv.analyse(wells, 80.0, NOW)["cuts"] == [2020]
    twice = pay({2018: 1.0, 2019: 1.0, 2020: .6, 2021: .3, 2022: .3, 2023: .3, 2024: .3, 2025: .3, 2026: .3})
    assert dv.analyse(twice, 80.0, NOW)["cuts"] == [2020, 2021]


def test_payments_set_in_another_currency_wobble_without_being_cuts():
    rng = np.random.default_rng(1)
    d = pay({y: 1.0 for y in range(2017, 2027)})
    a = dv.analyse(d * (1 + rng.normal(0, .03, len(d))), 50.0, NOW)
    assert a["varies"] and a["cuts"] == []


def test_a_confirmed_date_beats_the_estimate_and_an_old_one_does_not():
    d = pay({y: 1.0 for y in range(2018, 2027)})
    assert dv.analyse(d, 50.0, NOW, pd.Timestamp("2027-02-04"))["next_known"]
    assert not dv.analyse(d, 50.0, NOW, pd.Timestamp("2026-11-10"))["next_known"]
    assert not dv.analyse(d, 50.0, NOW, pd.NaT)["next_known"]


def test_affordability():
    s = fake_statements(3)
    m = dv.afford(s)
    assert m["of_profit"] == pytest.approx(.35) and m["paid"] == pytest.approx(.35 * s.loc["net_income"].iloc[-1]) and not m["with_preferred"]
    s.loc["div_paid", s.columns[-1]] = np.nan                       # AT&T's latest year looks like this
    assert dv.afford(s)["paid"] == pytest.approx(m["paid"]) and dv.afford(s)["with_preferred"]
    s.loc["div_all"] = 0.0
    assert dv.afford(s) is None and dv.afford(None) is None and math.isnan(dv.buybacks(None))


def test_the_verdict_is_one_sentence_and_at_most_two_facts():
    a, base = dv.analyse(pay({y: 1.0 for y in range(2015, 2027)}), 50.0, NOW), dv.afford(fake_statements(3))
    status, say, facts = dv.verdict(a, {**base, "of_profit": .35, "of_cash": .5, "net_debt": 1.0}, False, NOW)
    assert status == "ok" and "35 cents of each $1 of profit" in say and "50 cents" in say and facts == ["It hasn't been cut in the last 10 years."]
    assert dv.verdict(a, {**base, "of_profit": .5, "of_cash": 1.3, "net_debt": 1.0}, False, NOW)[0] == "watch"          # Coca-Cola's kind of year
    say, facts = dv.verdict(a, {**base, "profit": 100.0, "cfo": 164.0, "fcf": 41.0, "of_profit": 1.1, "of_cash": 2.65, "net_debt": 1.0}, False, NOW)[1:]
    assert "$1.10 of each $1 of profit and $2.65 of each $1 of free cash flow. That's more than it earned" in say and "capital spending" in facts[0]       # Enbridge
    status, say, facts = dv.verdict(a, {**base, "profit": -1.0, "of_profit": math.nan, "fcf": -1.0, "of_cash": math.nan, "net_debt": 6.0}, False, NOW)
    assert status == "watch" and "lost money" in say and len(facts) == 2
    assert "free cash flow" not in dv.verdict(a, {**base, "of_profit": .5, "of_cash": 9.0}, True, NOW)[1]                 # means nothing for a bank
    assert dv.verdict(a, None, False, NOW)[0] == "na"
    # A good payout doesn't hide a recent cut
    cut = dv.analyse(pay({**{y: 1.0 for y in range(2015, 2024)}, 2024: .5, 2025: .5, 2026: .5}), 50.0, NOW)
    assert dv.verdict(cut, {**base, "of_profit": .35, "of_cash": .5, "net_debt": 1.0}, False, NOW)[0] == "watch"


def test_growth_after_inflation():
    a = dv.analyse(pay({y: 1.0 * 1.05 ** (y - 2018) for y in range(2018, 2027)}), 100.0, NOW)
    cpi = pd.Series({y: 100 * 1.03 ** (y - 2018) for y in range(2018, 2027)})
    r = dv.after_inflation(a, cpi)
    assert r["prices"] == pytest.approx(.03) and r["real"] == pytest.approx(1.05 / 1.03 - 1)
    assert r["needed"] == pytest.approx(a["yearly"][2021] * 1.03**5) and (r["needed"] < a["yearly"][2026]) == (r["real"] > 0)
    assert dv.after_inflation(a, None) is None and dv.after_inflation(a, cpi[cpi.index > 2022]) is None


def test_the_inflation_file_is_averaged_by_year_and_gaps_are_skipped():
    from stockapp.market import CPI
    rows = [f"{y}-{m:02d}-01,{100 + (y - 2000) + m / 100}" for y in range(2000, 2027) for m in range(1, 13) if (y, m) != (2025, 10)] + ["2025-10-01,."]
    got = data.parse_cpi("observation_date,CPIAUCSL\n" + "\n".join(rows))
    assert got[2010] == pytest.approx(110.065) and math.isfinite(got[2025]) and got.index.is_monotonic_increasing
    with pytest.raises((LookupError, ValueError)):
        data.parse_cpi("<html>busy</html>")
    for t in CPI.values():                                          # the built-in tables: whole, in order, no typing slips
        assert list(t.index) == list(range(2005, 2027)) and t.pct_change().dropna().between(-.01, .09).all()


def test_sample_dividends_match_the_sample_yield():
    u = fake_universe(10)
    for tk, d in u["dividends"].items():
        c, a = u["company"][tk], dv.analyse(d, u["company"][tk]["price"], u["prices"][tk].index[-1])
        assert (a is None) == math.isnan(c["div_yield"])
        if a:
            assert a["yield"] == pytest.approx(c["div_yield"])


# ------------------------------------------------------------------ ranking and descriptions

def test_share_classes_share_a_place():
    q = [dict(symbol=s, longName=n, shortName=sh, marketCap=c, quoteType=t) for s, n, sh, c, t in (
        ("GOOG", "Alphabet Inc.", "", 90, "EQUITY"), ("GOOGL", "Alphabet Inc.", "", 91, "EQUITY"), ("AAPL", "Apple Inc.", "", 100, "EQUITY"), ("MSFT", "Microsoft Corporation", "", 80, "EQUITY"),
        ("SPY", "SPDR S&P 500", "", 95, "ETF"), ("AMZN.TO", "Amazon.com", "AMAZON.COM CDR (CAD HEDGED)", 99, "EQUITY"), ("XX", None, None, None, "EQUITY"))]
    assert data.rank_companies(q) == {"AAPL": 1, "GOOGL": 2, "GOOG": 2, "MSFT": 3}


def test_descriptions_stop_at_whole_sentences():
    t = "Apple Inc. is a company. It was founded by J. Smith in the U.S. in 1976. It sells phones! A fourth sentence."
    assert data.sentences(t) == "Apple Inc. is a company. It was founded by J. Smith in the U.S. in 1976. It sells phones!"
    assert data.sentences("One. " + "x" * 500 + ".") .startswith("One.") and data.sentences("") == ""


def test_every_listed_company_has_an_article():
    assert not [t for t in TOP_50 if t not in WIKI]
    assert all(t in WIKI for t in PEERS if t.endswith(".TO")) and all(WIKI[t] for t in CROSS_LISTED)


def test_growth_after_a_deep_cut_is_compared_with_before_the_cut():
    cpi = pd.Series({y: 100 * 1.03 ** (y - 2016) for y in range(2016, 2027)})
    a = dv.analyse(pay({2016: 1, 2017: .5, 2018: .1, 2019: .02, 2020: .02, 2021: .05, 2022: .1, 2023: .2, 2024: .3, 2025: .4, 2026: .4}), 50.0, NOW)
    cut = dv.before_the_cut(a, cpi, NOW)
    assert dv.after_inflation(a, cpi)["real"] > .4 and cut["year"] == 2016 and cut["below"] > .6
    back = dv.analyse(pay({2016: 1, 2017: 1, 2018: .5, 2019: 1, 2020: 1.1, 2021: 1.2, 2022: 1.3, 2023: 1.4, 2024: 1.5, 2025: 1.6, 2026: 1.6}), 50.0, NOW)
    assert dv.before_the_cut(back, cpi, NOW) is None                                        # it has caught up, so the cut is history
