"""Why 80%, what makes a range wide, and why past forecasts missed."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stockapp import risk
from stockapp.model import RANGES

ROOT = Path(__file__).resolve().parents[1]


def series(x, days):
    return pd.Series(100 * np.exp(np.cumsum(x)), days)


@pytest.fixture(scope="module")
def world():
    rng, days = np.random.default_rng(5), pd.bdate_range("2021-01-04", periods=1200)
    m, sec, own = (rng.normal(0, v, len(days)) for v in (.010, .008, .012))
    return {"market": series(m, days), "sector": series(m + sec, days), "stock": series(1.5 * m + sec + own, days), "days": days, "own": own, "m": m}


def test_swing_shares_add_up_and_find_the_truth(world):
    out = risk.swing_sources(world["stock"], world["market"], world["sector"])
    assert sum(out.values()) == pytest.approx(1) and min(out.values()) >= 0
    total = 1.5**2 * .010**2 + .008**2 + .012**2
    for k, v in (("market", 1.5**2 * .010**2), ("sector", .008**2), ("own", .012**2)):
        assert out[k] == pytest.approx(v / total, abs=.10)


def test_market_share_is_beta_squared_times_market_variance(world):
    from stockapp.model import raw_beta
    r = np.log(pd.concat([world["stock"], world["market"]], axis=1)).iloc[-521:]
    r = (r - r.shift(5)).dropna()
    b = raw_beta(world["stock"], world["market"])
    out = risk.swing_sources(world["stock"], world["market"])
    assert out["market"] == pytest.approx(b**2 * r.iloc[:, 1].var() / r.iloc[:, 0].var())
    assert out["sector"] == 0 and out["own"] == pytest.approx(1 - out["market"])


def test_short_history_gives_no_split(world):
    assert risk.swing_sources(world["stock"].iloc[:150], world["market"]) == {}


def test_report_day_share():
    assert risk.report_day_share(4, 1, 252) == pytest.approx(4 / 252)
    assert risk.report_day_share(4, 3, 252) == pytest.approx(36 / 284)


def _miss(i, j, actual, idx, days):
    return {"asof": days[i], "end": days[j], "q10": -.08, "q50": .005, "q90": .08, "actual": actual, "index": idx, "inside": int(-.08 <= actual <= .08)}


def test_a_miss_is_split_into_parts_that_add_up():
    days = pd.bdate_range("2024-01-01", periods=90)
    m, x = np.zeros(90), np.zeros(90)
    m[10], x[10] = -.10, -.12                       # the market falls 10%, beta 1.2
    x[35] = .15                                     # a good earnings report
    x[70] = -.11                                    # its own news
    stock, market = series(x, days), series(m, days)
    tests = pd.DataFrame([_miss(5, 26, -.12, -.10, days), _miss(26, 47, .15, 0, days), _miss(47, 68, 0, 0, days), _miss(68, 89, -.11, 0, days)])
    out = risk.explain_misses(tests, stock, market, pd.DataFrame(index=[days[35]]), 1.2)
    assert out["reason"].tolist() == ["market", "earnings", "other"]            # the third forecast was right, so it's not listed
    assert (out["market"] + out["earnings"] + out["other"]).tolist() == pytest.approx(out["actual"].tolist())
    assert risk.explain_misses(tests.iloc[2:3], stock, market, None, 1.2).empty


def test_saved_study_has_every_range_and_risk_group():
    d = json.loads((ROOT / "research" / "results.json").read_text())
    for h, r in d.items():
        lv = r["levels"]
        assert lv["80"] == r["caught"] and lv["50"] < lv["80"] < lv["95"]
        assert set(lv) == {str(k) for k in RANGES}
        g = r["by_risk"]
        assert sum(g[k]["tests"] for k in ("calm", "normal", "wild")) == r["tests"]
        assert sum(g[k]["tests"] * g[k]["80"] for k in ("calm", "normal", "wild")) / r["tests"] == pytest.approx(r["caught"], abs=.002)
        assert g["calm"]["width"] < g["normal"]["width"] < g["wild"]["width"]


def test_the_pages_show_it():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.session_state["keep_sample"] = True
    at.run()
    at.switch_page("views/forecast.py").run()
    said = " ".join(m.value for m in at.markdown)
    assert not at.exception and "No useful range is always right" in said and "80% range" in said
    at.switch_page("views/track_record.py").run()
    said = " ".join(m.value for m in at.markdown)
    assert not at.exception and "The main cause was" in said and "If only the market moved" in said and "News that hasn't happened" in said
    table = next(t.value for t in at.table if "Earnings days" in t.value.columns)
    pts = table[["Real move", "Market", "Earnings days", "The rest"]].map(lambda v: int(re.sub(r"[*%+]", "", v)))
    assert (pts.iloc[:, 1:].sum(axis=1) == pts.iloc[:, 0]).all()
