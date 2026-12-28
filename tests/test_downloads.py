"""Downloads run side by side. That only helps if the page then finds each one already done, so none may run twice."""
import threading
import types
from collections import Counter
from pathlib import Path

import streamlit as st

import loaders
from stockapp import data, factors
from stockapp.tickers import PEERS, benchmark_for

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_the_summary_downloads_everything_once_and_early(monkeypatch):
    from streamlit.testing.v1 import AppTest
    D, calls, early = loaders.sample_data(), Counter(), set()
    one = next(iter(D["company"]))
    company = lambda tk: {**D["company"][one], "ticker": tk}  # noqa: E731
    answers = {"get_prices": lambda tk: D["market"] if tk == benchmark_for("AAPL")[0] else D["prices"][one], "get_company": company,
               "get_statements": lambda tk: D["statements"][one], "get_earnings": lambda tk: D["earnings"][one], "get_analyst": lambda tk: D["analyst"][one],
               "get_rates": lambda ca: D["rates"], "get_dividends": lambda tk: D["dividends"][one], "get_balance": lambda tk: None,
               "get_ranks": lambda ca: {"AAPL": 1}, "get_about": lambda title: {"text": "Makes phones.", "url": "https://example.com"},
               "get_fx": lambda a, b: 1.0}

    def counted(name, fn):
        def call(*args):
            calls[(name, *args)] += 1
            if threading.current_thread().name.startswith("ThreadPoolExecutor"):
                early.add(name)
            return fn(*args)
        return call
    for name, f in list(vars(data).items()):
        if name.startswith("get_") and isinstance(f, types.FunctionType):
            monkeypatch.setattr(data, name, counted(name, answers.get(name, lambda *a: None)))
    monkeypatch.setattr(factors, "download", counted("factors", lambda ca: D["factors"]))
    st.cache_data.clear()
    try:
        at = AppTest.from_file(APP, default_timeout=60)
        at.query_params["ticker"] = "AAPL"
        at.run()
    finally:
        st.cache_data.clear()
    assert not at.exception
    assert [c for c, n in calls.items() if n > 1] == []
    assert {c[1] for c in calls if c[0] == "get_company"} == {"AAPL", *PEERS["AAPL"][:loaders.MOST_PEERS]}
    assert {c[0] for c in calls} == early               # the page never had to start a download itself
