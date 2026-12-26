"""The Track record page: the saved index study, the Sharpe and alpha boxes, and the page itself."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stockapp import risk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
import index_study  # noqa: E402


@pytest.fixture(scope="module")
def pair():
    rng, days = np.random.default_rng(3), pd.bdate_range("2021-01-04", periods=1261)
    m = rng.normal(.0004, .01, len(days))
    x = 1.2 * m + rng.normal(.0003, .012, len(days))
    return pd.Series(100 * np.exp(x.cumsum()), days), pd.Series(100 * np.exp(m.cumsum()), days)


def test_alpha_does_not_depend_on_the_weekday(pair):
    p, m = pair
    runs = [risk.attribution(p.iloc[:len(p) - k], m.iloc[:len(m) - k], .04) for k in range(6)]
    alphas = [r["alpha"] for r in runs]

    def one_weekday(k):
        r = pd.concat([p, m], axis=1).iloc[:len(p) - k].iloc[::-5].iloc[::-1].pct_change().dropna() - .04 * 5 / 252
        beta, a = np.polyfit(r.iloc[:, 1], r.iloc[:, 0], 1)
        return a * 252 / 5
    assert np.ptp(alphas) < .5 * np.ptp([one_weekday(k) for k in range(5)])
    assert runs[0]["beta"] == pytest.approx(1.2, abs=.15)
    for r in runs:
        assert r["from_cash"] + r["from_market"] + r["alpha"] == pytest.approx(r["total"])


def test_sharpe_and_alpha_use_the_same_average_returns(pair):
    p, m = pair
    at, a, b = risk.attribution(p, m, .04), risk.sharpe_parts(p, .04), risk.sharpe_parts(m, .04)
    assert at["total"] == pytest.approx(.04 + a["extra"]) and at["from_market"] == pytest.approx(at["beta"] * b["extra"])


def test_true_rate_is_the_wilson_interval():
    from stockapp.backtest import true_rate
    assert true_rate(50, 61) == pytest.approx((.705, .896), abs=.002)
    lo, hi = true_rate(10, 10)
    assert .6 < lo < 1 and hi == pytest.approx(1)


def test_sharpe_boxes_divide_to_the_answer(pair):
    x = risk.sharpe_parts(pair[0], .04)
    assert x["extra"] / x["volatility"] == pytest.approx(x["sharpe"]) == risk.sharpe_ratio(pair[0], .04)


def test_saved_index_study_adds_up():
    d = json.loads((ROOT / "research" / "index_results.json").read_text())
    g, new, old = d["growth"], d["new"], d["old"]
    assert len({len(v) for v in g.values()}) == 1 and len(g["dates"]) == new["months"] + 1
    for k in ("rule", "index", "all"):
        assert g[k][0] == 10000
        assert (g[k][-1] / 10000) ** (12 / new["months"]) - 1 == pytest.approx(new[k]["a_year"], abs=2e-4)
    assert old["to"] < new["from"] and 0 <= new["versions_ahead"] <= d["rule"]["versions_tried"] == 28
    assert new["gap_ci"][0] < new["rule"]["a_year"] - new["index"]["a_year"] < new["gap_ci"][1]


def test_rule_buys_the_best_and_pays_costs():
    names = [f"S{i}" for i in range(20)]
    d = pd.DataFrame({"next": [.10] * 10 + [0.0] * 10, "score": range(20, 0, -1)}, index=names)
    days = pd.to_datetime(["2020-01-31", "2020-02-29"])
    r = index_study.follow({t: d for t in days}, "score", .10, 1)          # never fewer than 10 companies
    assert r["all"].tolist() == pytest.approx([.05, .05])
    assert r["rule"].tolist() == pytest.approx([.10 - index_study.COST, .10])     # buys once, then nothing changes


def test_a_month_belongs_to_the_period_it_was_earned_in():
    x = pd.Series(1, index=pd.to_datetime(["2011-11-30", "2011-12-30", "2012-12-31"]))
    assert list(index_study.between(x, index_study.OLD).index) == [x.index[0]]
    assert list(index_study.between(x, index_study.NEW).index) == [x.index[2]]


def test_words_on_the_page_are_plain():
    text = (ROOT / "views" / "track_record.py").read_text()
    assert "\u2014" not in text and "\u2192" not in text


def test_the_page_opens_with_sample_companies():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/track_record.py").run()
    assert not at.exception and [t.label for t in at.tabs] == ["Forecast accuracy", "What drives the range", "Against the index", "Picking stocks"]
    said = " ".join(m.value for m in at.markdown)
    assert "For all companies together" in said and "alpha" in said and "our best rule made" in said and "large US stock funds beat the S&P 500" in said and "This is a different question from the range" in said
