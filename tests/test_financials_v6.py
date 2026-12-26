"""The main ratios and the beta explanation on the Financials page."""
from pathlib import Path

import numpy as np
import pytest

from stockapp import fundamentals, scorecard
from stockapp.glossary import TERMS
from stockapp.synthetic import fake_statements, fake_universe

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_ten_ratios_each_with_a_definition_and_a_typical_value():
    kinds = {who: [k for k, x in fundamentals.KEY_RATIOS.items() if x[4] in ("all", who)] for who in ("company", "bank")}
    assert len(kinds["company"]) == 10 and len(kinds["bank"]) == 8
    for name, term, *_ in fundamentals.KEY_RATIOS.values():
        assert all(TERMS[term][k] for k in ("what", "why", "watch")), name
    for g, x in scorecard.GOOD["groups"].items():
        want = kinds["bank" if g in (scorecard.BANKS, scorecard.INSURERS) else "company"]
        assert set(want) == set(x["typical"]), g


def test_the_ratios_by_hand():
    s = fake_statements(3)
    y = s.columns[-1]
    s.loc[["current_assets", "current_liabilities", "debt", "equity", "preferred", "cfo", "capex", "revenue"], y] = [30.0, 20, 50, 100, np.nan, 40, -10, 200]
    v = fundamentals.key_ratios({"pe": 25.0}, s, False)
    assert (v["current"], v["debt_equity"], v["fcf_margin"], v["pe"]) == pytest.approx((1.5, .5, .15, 25))
    s.loc["equity", y] = -5.0                                                           # after big buybacks: the ratio means nothing
    v = fundamentals.key_ratios({"pe": -4.0}, s, False)
    assert all(np.isnan(v[k]) for k in ("roe", "debt_equity", "pe"))
    assert np.isnan(fundamentals.key_ratios({}, s.drop(["current_assets", "current_liabilities"]), False)["current"])


@pytest.mark.parametrize("bank", [False, True])
def test_the_page_shows_them_and_beta_follows_from_the_swings(bank):
    from streamlit.testing.v1 import AppTest
    u = fake_universe(5)
    tk = next(t for t, c in u["company"].items() if ("Bank" in c["industry"]) == bank)
    at = AppTest.from_file(APP, default_timeout=300)
    at.session_state["keep_sample"] = True
    at.session_state["keep_sample_ticker"] = tk
    at.run()
    at.switch_page("views/financials.py").run()
    assert not at.exception
    names = {m.value for m in at.markdown}
    said = " ".join(names)
    for name, _, _, _, who in fundamentals.KEY_RATIOS.values():
        assert (name in names) == (who in ("all", "bank" if bank else "company")), name
    assert f"The {8 if bank else 10} most important ratios" in [x.value for x in at.subheader]
    assert "Beta: how much of that risk comes from the market" in said and "beta sets the return investors need" in said
    p = fundamentals.beta_parts(u["prices"][tk], u["market"])
    assert p["stock"] / p["market"] * p["correlation"] == pytest.approx(p["beta"])
