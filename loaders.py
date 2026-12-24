"""Everything the pages share: cached downloads, the stock on screen and the user's settings."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from stockapp import backtest as bt
from stockapp import dcf, peers as comps, scorecard
from stockapp.market import erp_asof, rate_asof
from stockapp.model import ModelConfig, adjusted_beta, capm, forecast, raw_beta
from stockapp.tickers import PEERS, TOP_50, benchmark_for, is_canadian
from ui import kept, ok

HOUR = 3600


# ------------------------------------------------------------------ downloads

@st.cache_resource(show_spinner=False)
def sample_data() -> dict:
    from stockapp.synthetic import fake_universe
    return fake_universe()


def _api():
    from stockapp import data
    return data


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_prices(tk):
    return _api().get_prices(tk)


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_many(tks):
    return _api().get_many_prices(list(tks))


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_facts(tk) -> dict:
    """Company facts, statements, earnings and analyst views, fetched side by side."""
    d = _api()
    with ThreadPoolExecutor(4) as ex:
        jobs = {"company": ex.submit(d.get_company, tk), "statements": ex.submit(d.get_statements, tk),
                "earnings": ex.submit(d.get_earnings, tk), "analyst": ex.submit(d.get_analyst, tk)}
        out = {k: j.result() for k, j in jobs.items()}
    if out["company"] is None:
        raise LookupError(tk)          # errors aren't cached, so the next visit tries again
    return out


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_earnings(tk):
    return _api().get_earnings(tk)


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_companies(tks: tuple) -> dict:
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(tks, ex.map(_api().get_company, tks)))
    got = {k: v for k, v in got.items() if v}
    if not got:
        raise LookupError("peers")
    return got


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_rates(canadian):
    r = _api().get_rates(canadian)
    if r is None:
        raise LookupError("rates")
    return r


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_fx(a, b):
    x = _api().get_fx(a, b)
    if not ok(x):
        raise LookupError("fx")
    return x


def maybe(fn, *args, default=None):
    try:
        return fn(*args)
    except Exception:  # noqa: BLE001
        return default


# ------------------------------------------------------------------ the stock on screen

@dataclass
class Stock:
    ticker: str
    name: str
    cur: str
    sample: bool
    prices: pd.Series
    market: pd.Series
    bench: str
    bench_tk: str
    rates: pd.Series | None
    company: dict | None
    statements: pd.DataFrame | None
    earnings: pd.DataFrame | None
    analyst: dict
    peers: list
    asof: pd.Timestamp
    price: float
    rate: float
    erp: float
    beta_raw: float
    beta: float
    cost_equity: float
    next_earnings: pd.Timestamp | None
    fx: float                       # reporting currency -> trading currency (NaN if unknown)

    @property
    def is_bank(self) -> bool:
        return bool(self.company and dcf.is_financial(self.company))


def load(ticker: str, sample: bool) -> Stock:
    if sample:
        D = sample_data()
        prices, market, rates = D["prices"][ticker], D["market"], D["rates"]
        facts = {k: D[k][ticker] for k in ("company", "statements", "earnings", "analyst")}
        bench_tk, bench, peers = "INDEX", "the sample index", D["peers"][ticker]
    else:
        bench_tk, bench = benchmark_for(ticker)
        prices, market = live_prices(ticker), live_prices(bench_tk)
        rates = maybe(live_rates, is_canadian(ticker))
        facts = maybe(live_facts, ticker, default={})
        peers = PEERS.get(ticker, [])
    if len(prices) < 510:
        raise ValueError("it has less than two years of price history, which this tool needs")
    co, asof = facts.get("company"), prices.index[-1]
    cur = (co or {}).get("currency") or ("CAD" if is_canadian(ticker) else "USD")
    rate, erp = rate_asof(rates, asof), erp_asof(asof)
    b_raw = raw_beta(prices, market)
    beta = adjusted_beta(b_raw)
    e = facts.get("earnings")
    later = e.index[e.index > asof] if e is not None else []
    rep = (co or {}).get("report_currency") or cur
    fx = 1.0 if rep == cur else maybe(live_fx, rep, cur, default=float("nan"))
    return Stock(ticker, (co or {}).get("name") or ticker, cur, sample, prices, market, bench, bench_tk, rates, co,
                 facts.get("statements"), e, facts.get("analyst") or {}, peers, asof, float(prices.iloc[-1]), rate, erp,
                 b_raw, beta, capm(rate, beta, erp), later[0] if len(later) else None, fx)


@st.cache_data(show_spinner=False)
def evidence() -> dict:
    """How the forecast formula did on past years it had never seen. Made by research/forecast_study.py."""
    return json.loads((Path(__file__).parent / "research" / "results.json").read_text())


def current() -> Stock:
    return st.session_state["_stock"]


NO_FACTS = ("Yahoo Finance didn't return company data just now. It often limits requests, so try again in a few minutes. "
            "Forecast and Track record only need prices and still work.")


# ------------------------------------------------------------------ the user's formula

FORMULA = {"capm": 10, "past": 0, "target": 0, "recent": 5, "year": 2, "typical": 3}


def formula(s: Stock) -> ModelConfig:
    """Forecast settings from the Forecast page, or the standard ones."""
    f = {k: kept(f"f_{k}", v) for k, v in FORMULA.items()}
    mean = (s.analyst.get("targets") or {}).get("mean")
    return ModelConfig(w_capm=f["capm"], w_past=f["past"], w_target=f["target"],
                       target_return=float(mean / s.price - 1) if ok(mean) else None,
                       v_recent=f["recent"], v_year=f["year"], v_typical=f["typical"])


def is_custom() -> bool:
    return any(kept(f"f_{k}", v) != v for k, v in FORMULA.items())


def formula_id(cfg: ModelConfig) -> tuple:
    """What makes two formulas different in a backtest (targets can't be backtested)."""
    t = cfg.w_capm + cfg.w_past
    v = cfg.v_recent + cfg.v_year + cfg.v_typical
    return (round(cfg.w_past / t, 4) if t else 0.0, *(round(x / v, 4) if v else 0.0 for x in (cfg.v_recent, cfg.v_year)))


def learned_scale(s: Stock) -> float:
    """The range correction, once the 50-stock test has shown it helps for this formula."""
    return st.session_state.get("learned", {}).get((s.sample, s.bench_tk, formula_id(formula(s))), 1.0)


@st.cache_data(ttl=6 * HOUR, show_spinner=False, max_entries=60)
def _forecast(tk, day, h, cfg: ModelConfig, _s: Stock):
    return forecast(_s.prices, _s.market, _s.asof, h, cfg, _s.rates, _s.earnings, _s.next_earnings, seed=42, keep_paths=True)


def get_forecast(s: Stock, h: int, standard: bool = False) -> dict:
    cfg = replace(ModelConfig() if standard else formula(s), n_sims=5000, range_scale=1.0 if standard else learned_scale(s))
    return _forecast(f"{s.ticker}{s.sample}", str(s.asof), h, cfg, s)


@st.cache_data(ttl=6 * HOUR, show_spinner=False, max_entries=60)
def _one_test(tk, day, h, fid, _cfg, _s: Stock):
    return bt.backtest({_s.ticker: _s.prices}, _s.market, h, 1260, {_s.ticker: _s.earnings}, _s.rates, cfg=_cfg)


def one_stock_test(s: Stock, h: int, standard: bool = False) -> pd.DataFrame:
    cfg = ModelConfig() if standard else formula(s)
    return _one_test(f"{s.ticker}{s.sample}", str(s.asof), h, formula_id(cfg), cfg, s)


@st.cache_data(ttl=6 * HOUR, show_spinner=False, max_entries=8)
def universe_test(sample, day, h, fid, _cfg) -> pd.DataFrame:
    bar = st.progress(0.0, text="Loading 50 stocks")
    if sample:
        D = sample_data()
        px, em, m, r = D["prices"], D["earnings"], D["market"], D["rates"]
    else:
        px, m, r = live_many(tuple(TOP_50)), live_prices("SPY"), maybe(live_rates, False)
        with ThreadPoolExecutor(4) as ex:
            em = dict(zip(px, ex.map(_api().get_earnings, px)))
    df = bt.backtest(px, m, h, 1260, em, r, cfg=_cfg, progress=lambda f, t: bar.progress(f, text=f"Testing {t}"))
    bar.empty()
    return df


# ------------------------------------------------------------------ peers and fair value

def load_peers(s: Stock, tks: list[str]) -> list[dict]:
    got = {t: sample_data()["company"][t] for t in tks if t in sample_data()["company"]} if s.sample else \
        maybe(live_companies, tuple(tks), default={}) if tks else {}
    out = []
    for c in got.values():
        fx = 1.0 if c["currency"] == s.cur else maybe(live_fx, c["currency"], s.cur, default=float("nan"))
        out.append({**c, "cap_common": c["market_cap"] * fx})
    return out


def peer_list(s: Stock) -> list[str]:
    txt = kept(f"peers_{s.ticker}", ", ".join(s.peers[:4]))
    return [t for t in dict.fromkeys(x.strip().upper() for x in txt.split(",")) if t and t != s.ticker][:6]


def can_value(s: Stock) -> str | None:
    """Why a DCF can't be done, or None if it can."""
    if not s.company or s.statements is None:
        return NO_FACTS
    if not ok(s.company["shares"]) or not ok(s.company["market_cap"]):
        return "Yahoo Finance didn't return a share count, so a value per share can't be worked out."
    if not ok(s.fx):
        return (f"This company reports in {s.company['report_currency']} but trades in {s.cur}, and the exchange rate didn't load. "
                "Mixing currencies would give a wrong value.")
    return None


def dcf_setup(s: Stock):
    """(starting inputs, WACC parts, notes) from the company's own numbers."""
    return dcf.default_inputs(s.statements, s.company, s.cost_equity, s.rate, s.analyst.get("growth", float("nan")), s.fx)


DCF_KEYS = {"g": ("growth", 100), "m": ("margin_target", 100), "w": ("wacc", 100), "tg": ("terminal_growth", 100),
            "s2c": ("sales_to_capital", 1), "roic": ("terminal_roic", 100)}


def dcf_defaults(base) -> dict:
    return {k: round(getattr(base, f) * m, 1) for k, (f, m) in DCF_KEYS.items()}


def dcf_inputs(s: Stock):
    base = dcf_setup(s)[0]
    d = dcf_defaults(base)
    return replace(base, **{f: kept(f"dcf_{k}_{s.ticker}", d[k]) / m for k, (f, m) in DCF_KEYS.items()})


def bank_defaults(s: Stock) -> dict:
    eq, pref = s.statements.loc["equity"], s.statements.loc["preferred"].iloc[-1]
    pay = s.company["payout"]
    return {"book": float(eq.iloc[-1] - (pref if ok(float(pref)) else 0)) / s.company["shares"] * s.fx,
            "roe": round(float(np.clip(s.statements.loc["net_income"].iloc[-1] / eq.iloc[-2:].mean(), 0, 0.35)) * 100, 1),
            "pay": float(round(np.clip(pay, 0, 1) * 20) * 5) if ok(pay) else 35.0,
            "ke": round(s.cost_equity * 100, 1)}


def bank_value(s: Stock) -> dict:
    d = bank_defaults(s)
    roe, pay, ke = (kept(f"bank_{k}_{s.ticker}", d[k]) / 100 for k in ("roe", "pay", "ke"))
    return dcf.excess_return_value(d["book"], roe, pay, ke) | {"book": d["book"], "roe": roe, "pay": pay, "ke": ke}


def usd_rate(s: Stock) -> float:
    """Reporting currency -> US dollars, for comparing company size."""
    rep = (s.company or {}).get("report_currency") or s.cur
    return 1.0 if rep == "USD" else maybe(live_fx, rep, "USD", default=float("nan"))


def scenario_values(s: Stock) -> dict[str, float]:
    """Bear, base and bull value per share, from the assumptions set on the Valuation page."""
    if can_value(s) is not None:
        return {}
    if s.is_bank:
        v = bank_value(s)
        out = {}
        for name, d_roe, d_ke in (("Bear", -.02, .01), ("Base", 0, 0), ("Bull", .02, -.01)):
            out[name] = dcf.excess_return_value(v["book"], v["roe"] + d_roe, v["pay"], v["ke"] + d_ke)["per_share"]
        return out
    return {n: a["per_share"] for n, a in dcf.scenarios(dcf_inputs(s)).items()}


METHODS = {"Cash flow model": 5, "Peer multiples": 5, "Analyst targets": 5}


def fair_values(s: Stock) -> dict[str, float]:
    """Value per share by method. NaN where a method has no answer."""
    out = dict.fromkeys(METHODS, float("nan"))
    if can_value(s) is None:
        try:
            out["Cash flow model"] = bank_value(s)["per_share"] if s.is_bank else dcf.value(dcf_inputs(s))["per_share"]
        except ValueError:
            pass
    if s.company and s.company["currency"] == s.company["report_currency"]:
        ps = load_peers(s, peer_list(s))
        if len(ps) >= 2:
            imp = comps.implied_prices(s.company, comps.peer_medians(comps.peer_table(s.company, ps)))
            if imp:
                out["Peer multiples"] = imp.get("Forward P/E", next(iter(imp.values())))
    t = (s.analyst.get("targets") or {}).get("mean")
    if ok(t):
        out["Analyst targets"] = float(t)
    return out


def blended(s: Stock) -> tuple[float, dict, dict]:
    v = fair_values(s)
    fair, share = comps.blend(v, {k: kept(f"mix_{k}", d) for k, d in METHODS.items()})
    return fair, share, v


# ------------------------------------------------------------------ scorecard

def weights() -> dict[str, float]:
    return {f: kept(f"w_{f}", d) for f, d in scorecard.STYLES["Balanced"].items()}


def scale() -> pd.DataFrame:
    return st.session_state.get("scale_table", scorecard.default_scale())


def rate_stock(s: Stock) -> pd.DataFrame | None:
    if not s.company:
        return None
    return scorecard.rate(s.company, s.statements, s.prices, s.market, s.beta, s.fx, scale())


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def measure_many(sample, tks: tuple, day) -> dict:
    """Raw metrics for many companies: {ticker: (name, is_bank, metrics)}. Slow the first time."""
    bar, out = st.progress(0.0, text="Loading companies"), {}
    if sample:
        D = sample_data()
        px, m = D["prices"], D["market"]
    else:
        px = live_many(tuple(tks))
    for k, t in enumerate(tks):
        bar.progress((k + 1) / len(tks), text=f"Reading {t}")
        f = {"company": D["company"].get(t), "statements": D["statements"].get(t)} if sample else maybe(live_facts, t, default={})
        c = f.get("company")
        if not c or t not in px or len(px[t]) < 300:
            continue
        mk = m if sample else live_prices(benchmark_for(t)[0])
        fx = 1.0 if c["report_currency"] == c["currency"] else maybe(live_fx, c["report_currency"], c["currency"], default=float("nan"))
        out[t] = (c["name"], dcf.is_financial(c), scorecard.measure(c, f.get("statements"), px[t], mk, adjusted_beta(raw_beta(px[t], mk)), fx))
    bar.empty()
    return out
