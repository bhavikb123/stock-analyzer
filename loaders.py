"""Everything the pages share: cached downloads, the stock on screen and the user's settings."""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

from stockapp import backtest as bt
from stockapp import analysts, dcf, fundamentals, peers as comps, risk, scorecard
from stockapp.dividends import afford, analyse, share_prices
from stockapp.market import CPI, erp_asof, rate_asof
from stockapp.model import RANGES, ModelConfig, adjusted_beta, capm, forecast, raw_beta
from stockapp.tickers import CROSS_LISTED, NAMES, PEERS, TOP_50, WIKI, benchmark_for, is_canadian
from stockapp.weights import round_100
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


@st.cache_data(ttl=7 * 24 * HOUR, show_spinner=False)
def live_prices_2008(tk):
    """The 2008 crisis is older than the ten years we normally load."""
    return _api().get_prices_between(tk, "2007-09-01", "2009-04-30")


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_many(tks):
    return _api().get_many_prices(list(tks))


class Partial(Exception):
    """Yahoo answered only part of a request. Errors aren't kept for hours, so a half answer isn't either."""


def missing_parts(tk: str, facts: dict) -> list[str]:
    """What Yahoo left out, in words. Small companies may have no analysts, so only expect them for the ones we list."""
    a, c = facts.get("analyst") or {}, facts.get("company") or {}
    big = tk in NAMES
    return [name for name, gone in (
        ("company ratios", big and not ok(c.get("op_margin"))), ("financial reports", big and facts.get("statements") is None),
        ("analyst estimates", big and not (a.get("targets") and a.get("estimates")) or bool(c.get("backup")))) if gone]


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def _full_facts(tk) -> dict:
    out = _fetch_facts(tk)
    if out["missing"]:
        raise Partial(out)
    return out


@st.cache_data(ttl=600, show_spinner=False)
def live_facts(tk) -> dict:
    """A complete answer is kept for hours. A partial one is kept for ten minutes, because asking more often makes Yahoo refuse for longer."""
    try:
        return _full_facts(tk)
    except Partial as e:
        return e.args[0]


def _one_currency(c: dict) -> dict:
    """Ratios that mix the price's currency with the accounts' currency, put right."""
    a, b = c["report_currency"], c["currency"]
    return c if a == b else _api().one_currency(c, maybe(live_fx, a, b, default=float("nan")))


def _best_targets(tk: str, c: dict) -> dict:
    """How many analysts set the average target. A company with two listings gets the one more analysts cover, in this listing's
    currency: 3 of them have a target for Shopify in Toronto, and about 50 for the same company in New York."""
    here, other = c.get("n_targets", float("nan")), None if c.get("backup") else CROSS_LISTED.get(tk)
    o = maybe(_api().get_company, other) if other else None
    if o and o["targets"].get("mean") and ok(o["n_targets"]) and not here >= o["n_targets"]:
        fx = maybe(live_fx, o["currency"], c["currency"], default=float("nan"))
        if ok(fx):
            return {"targets": {k: v * fx for k, v in o["targets"].items()}, "n_targets": o["n_targets"], "targets_on": other}
    return {"n_targets": here}


def _fetch_facts(tk) -> dict:
    """Company facts, statements, earnings and analyst views, fetched side by side."""
    d = _api()
    with ThreadPoolExecutor(4) as ex:
        jobs = {"company": ex.submit(d.get_company, tk), "statements": ex.submit(d.get_statements, tk),
                "earnings": ex.submit(d.get_earnings, tk), "analyst": ex.submit(d.get_analyst, tk)}
        out = {k: j.result() for k, j in jobs.items()}
    if out["company"] is None:
        raise LookupError(tk)          # errors aren't cached, so the next visit tries again
    c = out["company"] = _one_currency(out["company"])
    fx = 1.0 if c["report_currency"] == c["currency"] else maybe(live_fx, c["report_currency"], c["currency"], default=float("nan"))
    out["company"] = d.sound_ratios(c, out["statements"], fx)
    out["analyst"] = out["analyst"] | _best_targets(tk, c)
    out["missing"] = missing_parts(tk, out)
    return out


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_earnings(tk):
    return _api().get_earnings(tk)


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def _full_companies(tks: tuple) -> dict:
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(tks, ex.map(_api().get_company, tks)))
    got = {k: _one_currency(v) for k, v in got.items() if v and (ok(v["op_margin"]) or k not in NAMES)}
    if len(got) < len(tks) or any(c.get("backup") for c in got.values()):
        raise Partial(got)
    return got


@st.cache_data(ttl=600, show_spinner=False)
def live_companies(tks: tuple) -> dict:
    try:
        return _full_companies(tks)
    except Partial as e:
        return e.args[0]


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


@st.cache_data(ttl=7 * 24 * HOUR, show_spinner=False)
def live_factors(canadian: bool = False):
    """Daily size, value and momentum returns from Ken French's library, which adds a month at a time."""
    from stockapp import factors
    return factors.download(canadian)


def what_is_missing(s: Stock) -> str:
    """One or two sentences about the data Yahoo didn't send. Empty if it's all there."""
    if s.company and s.company.get("backup"):
        return (f"**This isn't live company data, because Yahoo Finance isn't sending it right now.** These are backup figures, worked out from the company's accounts "
                f"up to {s.company['backup']:%b %d, %Y}. Prices still update as usual. Analysts' forecasts are missing, so the score and fair value can differ from the usual ones.")
    return f"Yahoo Finance didn't send {' or '.join(s.missing)} just now, so some numbers below are incomplete. This usually clears in a few minutes." if s.missing else ""


def forget_partial():
    live_facts.clear()
    live_companies.clear()


def maybe(fn, *args, default=None):
    try:
        return fn(*args)
    except Exception:  # noqa: BLE001
        return default


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_dividends(tk):
    return _api().get_dividends(tk)


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_balance(tk):
    return _api().get_balance(tk)


@st.cache_data(ttl=7 * 24 * HOUR, show_spinner=False)
def live_about(title):
    return _api().get_about(title)


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def live_ranks(canadian):
    return _api().get_ranks(canadian)


@st.cache_data(ttl=600, show_spinner=False)
def _quiet(name, arg, _fn):
    """For extras a page can do without: remember a failure for ten minutes, so it doesn't slow every click."""
    return maybe(_fn, arg)


_pool = ThreadPoolExecutor(6)         # few enough that Yahoo doesn't see a flood


def start_downloads(tk: str, summary: bool = False) -> None:
    """Ask for everything a page needs at the same time, because one after the other takes three times as long.

    Nothing here waits. When the page asks for a download that's already on its way, st.cache_data makes it wait for that one
    and doesn't download it twice. So the calls below must match the ones the pages make."""
    if st.session_state.get("_started") == (tk, summary):
        return
    st.session_state["_started"] = (tk, summary)
    _api()                              # import it here, before several threads need it
    ca = is_canadian(tk)
    jobs = [(live_prices, tk), (live_prices, benchmark_for(tk)[0]), (live_facts, tk), (live_rates, ca)]
    if summary:
        jobs += [(_quiet, "dividends", tk, live_dividends), (_quiet, "factors", ca, live_factors), (_quiet, "balance", tk, live_balance),
                 (_quiet, "ranks", ca, live_ranks)]
        jobs += [(_quiet, "about", WIKI[tk], live_about)] if tk in WIKI else []
        jobs += [(live_companies, tuple(PEERS[tk][:MOST_PEERS]))] if PEERS.get(tk) else []
    ctx = get_script_run_ctx()

    def run(fn, *args):
        add_script_run_ctx(threading.current_thread(), ctx)
        maybe(fn, *args)                # if it fails, the page asks again itself and explains
    for j in jobs:
        _pool.submit(run, *j)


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
    missing: list                   # what Yahoo didn't send this time, in words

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
    return Stock(ticker, (co or {}).get("name") or NAMES.get(ticker, ticker), cur, sample, prices, market, bench, bench_tk, rates, co,
                 facts.get("statements"), e, facts.get("analyst") or {}, peers, asof, float(prices.iloc[-1]), rate, erp,
                 b_raw, beta, capm(rate, beta, erp), later[0] if len(later) else None, fx,
                 facts.get("missing", [] if facts else ["company data"]))


@st.cache_data(show_spinner=False)
def evidence() -> dict:
    """How the forecast formula did on past years it had never seen. Made by research/forecast_study.py."""
    return json.loads((Path(__file__).parent / "research" / "results.json").read_text())


@st.cache_data(show_spinner=False)
def index_study() -> dict:
    """How a stock-picking rule did against the S&P 500. Made by research/index_study.py."""
    return json.loads((Path(__file__).parent / "research" / "index_results.json").read_text())


@st.cache_data(show_spinner=False)
def analyst_study() -> dict:
    """How right each firm's targets were, and the tests behind their weights. Made by research/analyst_study.py."""
    return json.loads((Path(__file__).parent / "research" / "analyst_results.json").read_text())


@st.cache_data(show_spinner=False)
def factor_study() -> dict:
    """What size, value and momentum add to CAPM. Made by research/factor_study.py."""
    return json.loads((Path(__file__).parent / "research" / "factor_results.json").read_text())


def dividends(s: Stock) -> pd.Series | None:
    """Every dividend per share. Empty if it never paid one, None if Yahoo didn't answer."""
    return sample_data()["dividends"][s.ticker] if s.sample else _quiet("dividends", s.ticker, live_dividends)


@st.cache_data(ttl=7 * 24 * HOUR, show_spinner=False)
def live_cpi(cur):
    return _api().get_cpi(cur)


def consumer_prices(s: Stock) -> pd.Series | None:
    """Yearly average consumer prices where the stock trades. None if its currency isn't covered."""
    if s.cur not in CPI:
        return None
    live = None if s.sample else _quiet(f"cpi{s.cur}", s.cur, live_cpi)
    return CPI[s.cur] if live is None else live


def dividend_yield(s: Stock) -> float:
    """The same yield the Dividends page shows. 0 if it pays none."""
    return _yield(s.company, dividends(s), s.price, s.asof)


def _yield(company: dict | None, paid: pd.Series | None, price: float, asof) -> float:
    """The latest payment × payments a year. Yahoo's own figure is the fallback: it can already count a raise that hasn't been paid yet."""
    if paid is None:
        y = (company or {}).get("div_yield")
        return y if ok(y) else 0.0
    a = analyse(paid, price, asof)
    return a["yield"] if a else 0.0


def peer_yield(s: Stock, p: dict) -> float:
    """A peer's dividend yield, worked out like the company's own."""
    return _yield(p, sample_data()["dividends"].get(p["ticker"]) if s.sample else _quiet("dividends", p["ticker"], live_dividends), p["price"], s.asof)


def real_prices(s: Stock) -> pd.Series:
    """What a share really cost each day. s.prices is lowered for the dividends paid since, which suits returns but not a price chart."""
    return s.prices if s.sample else share_prices(s.prices, dividends(s))


def balance(s: Stock) -> pd.Series | None:
    """The newest quarter's balance sheet, or None if only the annual one is there."""
    return None if s.sample else _quiet("balance", s.ticker, live_balance)


def about(s: Stock) -> dict | None:
    """What the company does: {text, url, source}. Wikipedia for the companies checked by hand, otherwise Yahoo's profile."""
    w = _quiet("about", WIKI[s.ticker], live_about) if not s.sample and s.ticker in WIKI else None
    if w:
        return {**w, "source": "Wikipedia"}
    text = (s.company or {}).get("summary")
    if not text:
        return None
    return {"text": text if s.sample else _api().sentences(text), "url": None, "source": "" if s.sample else "Yahoo Finance company profile"}


def size_rank(s: Stock) -> tuple[int, str] | None:
    """(place by market cap, among what)."""
    if s.sample:
        caps = {t: c["market_cap"] for t, c in sample_data()["company"].items()}
        return 1 + sum(v > caps[s.ticker] for v in caps.values()), f"of {len(caps)} sample companies"
    ca = is_canadian(s.ticker)
    place = (_quiet("ranks", ca, live_ranks) or {}).get(s.ticker)
    return (place, "on the Toronto Stock Exchange" if ca else "on US exchanges") if place else None


def volatility(s: Stock) -> tuple[float, float]:
    """(the stock, its index): yearly volatility from daily moves over the last year. Every page shows this one."""
    return fundamentals.volatility(s.prices), fundamentals.volatility(s.market)


def current() -> Stock:
    return st.session_state["_stock"]


NO_FACTS = ("Yahoo Finance didn't return company data just now. It often limits requests, so try again in a few minutes. "
            "Forecast and Track record only need prices and still work.")


# ------------------------------------------------------------------ the user's formula

FORMULA = {"factor": 80, "capm": 0, "past": 0, "target": 20, "recent": 50, "year": 20, "typical": 30}       # in %
DIRECTION, VOLATILITY = ("factor", "capm", "past", "target"), ("recent", "year", "typical")
STUDY = "https://github.com/bhavikb123/stock-analyzer/blob/live/research/README.md"      # how it was chosen and tested


def formula_weights() -> dict[str, int]:
    """The weights in use. The direction's four and the volatility's three each add up to 100."""
    f = {k: kept(f"f_{k}", v) for k, v in FORMULA.items()}
    for group in (DIRECTION, VOLATILITY):
        if sum(f[k] for k in group) != 100:                 # set in an older version, on a scale of 0 to 10
            f |= round_100({k: f[k] for k in group} if any(f[k] for k in group) else {k: FORMULA[k] for k in group})
    return f


def factors(s: Stock) -> pd.DataFrame | None:
    """Size, value and momentum: for US stocks, or for the US and Canada together for a Canadian listing. None if French's site doesn't answer."""
    return sample_data()["factors"] if s.sample else _quiet("factors", is_canadian(s.ticker), live_factors)


def firm_targets(s: Stock) -> pd.DataFrame | None:
    """Each firm's past price targets. None for a company with two listings: some of its targets are in US dollars and some in Canadian ones,
    and Yahoo doesn't say which."""
    t = s.analyst.get("firms")
    return None if t is None or not len(t) or s.ticker in CROSS_LISTED or is_canadian(s.ticker) else t


def analyst_view(s: Stock) -> dict | None:
    """What analysts expect: {target, plain, firms, old}. `target` weights each firm by how fresh its target is and by its record.
    `firms` is None, and `target` is Yahoo's plain average, if there aren't enough firms with a date and a price.
    `old` is the list's newest date if that's over a month ago (see analysts.now)."""
    plain, t = (s.analyst.get("targets") or {}).get("mean"), firm_targets(s)
    if t is not None:
        w = analysts.weigh(t, s.price, s.asof, analyst_study()["records"])
        if ok(analysts.average(w)):
            target, old = analysts.now(w, float(plain) if ok(plain) else float("nan"), s.asof)
            return {"target": target, "plain": plain, "firms": w, "old": old}
    return {"target": float(plain), "plain": plain, "firms": None, "old": None} if ok(plain) else None


def formula(s: Stock, standard: bool = False) -> ModelConfig:
    """Forecast settings from the Forecast page, or the default ones."""
    f, view = FORMULA if standard else formula_weights(), analyst_view(s)
    return ModelConfig(w_factor=f["factor"], w_capm=f["capm"], w_past=f["past"], w_target=f["target"],
                       target_return=float(view["target"] / s.price - 1) + dividend_yield(s) if view else None,      # a target is a share price, so add the dividends
                       v_recent=f["recent"], v_year=f["year"], v_typical=f["typical"])


def is_custom() -> bool:
    """Did the user really change the formula? Moving a slider there and back doesn't count."""
    f = formula_weights()
    return any(abs(f[k] - v) > 1 for k, v in FORMULA.items())


def formula_id(cfg: ModelConfig, has_factors: bool = True, has_targets: bool = True) -> tuple:
    """What makes two formulas different in a backtest. Without factor data that part is CAPM, and without past targets that part drops out."""
    parts = [cfg.w_factor if has_factors else 0, cfg.w_capm if has_factors else cfg.w_capm + cfg.w_factor, cfg.w_past, cfg.w_target if has_targets else 0]
    vols = [cfg.v_recent, cfg.v_year, cfg.v_typical]
    return tuple(round(x / sum(g), 4) if sum(g) else 0.0 for g in (parts, vols) for x in g)


def _test_id(s: Stock, cfg: ModelConfig) -> tuple:
    return formula_id(cfg, factors(s) is not None, firm_targets(s) is not None)


def same_backtest(s: Stock) -> bool:
    """True if the user's formula only differs from the default one in ways that can't be tested on this stock's past."""
    return _test_id(s, formula(s)) == _test_id(s, formula(s, True))


@st.cache_data(ttl=6 * HOUR, show_spinner=False, max_entries=60)
def _forecast(tk, day, h, cfg: ModelConfig, pays: float, has_factors: bool, _s: Stock):
    """The model works with total returns. A share price falls by each dividend, so take those out of everything called a price.

    `endings` keeps the total return, because that's what an owner earns."""
    f = forecast(_s.prices, _s.market, _s.asof, h, cfg, _s.rates, _s.earnings, _s.next_earnings, seed=42, keep_paths=True, factors=factors(_s))
    out = np.log1p(pays) / 252
    return f | {q: f[q] - out * h for r in RANGES.values() for q in r} | {"q50": f["q50"] - out * h, "paths": f["paths"] * np.exp(-out * np.arange(h + 1)),
                                                                        "dividends": pays * _s.price * h / 252}


def crash_table(s: Stock) -> dict:
    """{crash: (the index's fall, what the stock did)}. The second is NaN if the prices didn't load, None if it wasn't trading at the start."""
    out = {}
    for name, (start, end, fall) in risk.CRASHES.get(s.bench, risk.CRASHES["S&P 500"]).items():
        px = s.prices if s.sample or s.prices.index[0] <= pd.Timestamp(start) else _quiet("2008", s.ticker, live_prices_2008)
        move = risk.crash_move(px, start, end) if px is not None and len(px) else float("nan")
        out[name] = fall, None if px is not None and not ok(move) else move
    return out


def get_forecast(s: Stock, h: int, standard: bool = False) -> dict:
    """The forecast of the share price with the user's formula. standard=True ignores their sliders. is_custom() says whether the two differ."""
    cfg = replace(formula(s, standard), n_sims=5000)
    return _forecast(f"{s.ticker}{s.sample}", str(s.asof), h, cfg, dividend_yield(s), factors(s) is not None, s)


def chance_of_loss(f: dict) -> float:
    return float((f["endings"] < 0).mean())


def rosy(s: Stock, h: int) -> str:
    """A warning when the user's own formula all but rules out a loss that ours doesn't. Empty otherwise."""
    if not is_custom():
        return ""
    mine, ours = chance_of_loss(get_forecast(s, h)), chance_of_loss(get_forecast(s, h, standard=True))
    if mine >= .2 or mine >= ours - .1:
        return ""
    return f"With your formula, the chance of losing money is only {mine:.0%}. With the default one it's {ours:.0%}, so this comes from your settings, not the company."


def sector_prices(s: Stock) -> tuple[str, pd.Series, str] | None:
    """(fund's ticker, its prices, what it covers) for the stock's industry, or its sector. None if there's no fund or Yahoo didn't answer."""
    c = s.company or {}
    fund = risk.peer_fund(c.get("industry") or "", c.get("sector") or "", is_canadian(s.ticker))
    px = maybe(live_prices, fund[0]) if fund and not s.sample else None
    return (fund[0], px, fund[1]) if px is not None and len(px) > 520 else None


@st.cache_data(ttl=6 * HOUR, show_spinner=False, max_entries=60)
def _one_test(tk, day, h, fid, _cfg, _s: Stock):
    past = firm_targets(_s)
    return bt.backtest({_s.ticker: _s.prices}, _s.market, h, 1260, {_s.ticker: _s.earnings}, _s.rates, cfg=_cfg, factors=factors(_s),
                       targets={_s.ticker: (past, real_prices(_s))} if past is not None else None, records=analyst_study()["records"])


def one_stock_test(s: Stock, h: int, standard: bool = False) -> pd.DataFrame:
    cfg = formula(s, standard)
    return _one_test(f"{s.ticker}{s.sample}", str(s.asof), h, _test_id(s, cfg), cfg, s)


# ------------------------------------------------------------------ peers and fair value

def load_peers(s: Stock, tks: list[str]) -> list[dict]:
    got = {t: sample_data()["company"][t] for t in tks if t in sample_data()["company"]} if s.sample else \
        maybe(live_companies, tuple(tks), default={}) if tks else {}
    out = []
    for c in got.values():
        fx = 1.0 if c["currency"] == s.cur else maybe(live_fx, c["currency"], s.cur, default=float("nan"))
        out.append({**c, "cap_common": c["market_cap"] * fx})
    return out


MOST_PEERS = 6


def peer_list(s: Stock, standard: bool = False) -> list[str]:
    if standard:
        return s.peers[:MOST_PEERS]
    txt = kept(f"peers_{s.ticker}", ", ".join(s.peers))
    return [t for t in dict.fromkeys(x.strip().upper() for x in txt.split(",")) if t and t != s.ticker][:MOST_PEERS]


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


def dcf_rate(s: Stock) -> float:
    """The bond yield in the currency of the cash flows. Shopify trades in Canadian dollars but earns and reports in US ones."""
    if s.sample or s.cur == "USD" or (s.company or {}).get("report_currency") != "USD":
        return s.rate
    us = maybe(live_rates, False)
    return s.rate if us is None else rate_asof(us, s.asof)


def dcf_setup(s: Stock):
    """(starting inputs, WACC parts, notes) from the company's own numbers."""
    rate = dcf_rate(s)
    return dcf.default_inputs(s.statements, s.company, capm(rate, s.beta, s.erp), rate, s.analyst.get("growth", float("nan")), s.fx, s.asof,
                              ((s.analyst.get("estimates") or {}).get("revenue") or {}).get("0y"), balance(s))


DCF_KEYS = {"g": ("growth", 100), "m": ("margin_target", 100), "w": ("wacc", 100), "tg": ("terminal_growth", 100),
            "s2c": ("sales_to_capital", 1), "roic": ("terminal_roic", 100)}


def dcf_defaults(base) -> dict:
    return {k: round(getattr(base, f) * m, 1) for k, (f, m) in DCF_KEYS.items()}


def dcf_inputs(s: Stock, standard: bool = False):
    base = dcf_setup(s)[0]
    d = dcf_defaults(base)
    mine = {} if standard else {k: x for k in DCF_KEYS if (x := kept(f"dcf_{k}_{s.ticker}", d[k])) != d[k]}      # the sliders round, our own start doesn't
    return replace(base, **{DCF_KEYS[k][0]: x / DCF_KEYS[k][1] for k, x in mine.items()})


def bank_defaults(s: Stock) -> dict:
    b, paid = s.statements.iloc[:, -1], afford(s.statements)
    pay = paid["of_profit"] if paid else s.company["payout"]           # the same one as on the Dividends page
    newest = balance(s)
    if newest is not None and newest.name > b.name:
        b = newest.reindex(b.index).fillna(b).rename(newest.name)       # fillna keeps the values, not the date
    year, pref = b.name, b["preferred"]
    return {"book": float(b["equity"] - (pref if ok(float(pref)) else 0)) / s.company["shares"] * s.fx, "date": year,
            "age": max((s.asof - year).days / 365.25, 0.0) if isinstance(year, pd.Timestamp) else 0.0,
            "roe": round(float(np.clip(fundamentals.roe(s.statements), 0, 0.35)) * 100, 1),
            "pay": float(round(np.clip(pay, 0, 1) * 100)) if ok(pay) else 35.0,
            "ke": round(s.cost_equity * 100, 1)}


def bank_value(s: Stock) -> dict:
    d = bank_defaults(s)
    roe, pay, ke = (kept(f"bank_{k}_{s.ticker}", d[k]) / 100 for k in ("roe", "pay", "ke"))
    return dcf.excess_return_value(d["book"], roe, pay, ke, age=d["age"]) | {"book": d["book"], "roe": roe, "pay": pay, "ke": ke, "age": d["age"], "date": d["date"]}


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
            out[name] = dcf.excess_return_value(v["book"], v["roe"] + d_roe, v["pay"], v["ke"] + d_ke, age=v["age"])["per_share"]
        return out
    return {n: a["per_share"] for n, a in dcf.scenarios(dcf_inputs(s)).items()}


METHODS = tuple(comps.START)


def next_growth(s: Stock) -> float:
    """What analysts expect sales to grow next financial year."""
    g = s.analyst.get("growth", float("nan"))
    return float(g) if ok(g) else float("nan")


def own_history(s: Stock) -> dict | None:
    """The stock's own usual P/E, and the value it gives. The value is missing if the last year's profit wasn't a normal one.
    None if there's no usual P/E, or if the profit is in another currency than the price."""
    if (s.company or {}).get("report_currency", s.cur) != s.cur:
        return None
    own = comps.own_history(s.earnings, real_prices(s))
    if own and (comps.odd_year(own["eps"], (s.company or {}).get("eps_fwd", float("nan"))) or recent_loss(s)):
        own["value"] = float("nan")
    return own


def recent_loss(s: Stock) -> bool:
    """Without analysts' forecasts, a loss in one of the last four quarters is the sign that the year's profit wasn't a normal one."""
    if not (s.company or {}).get("backup") or s.earnings is None or "eps_reported" not in s.earnings:
        return False
    return bool((s.earnings["eps_reported"].dropna().sort_index().iloc[-4:] < 0).any())


def fits(s: Stock) -> dict[str, tuple[bool | None, str]]:
    """How well each method suits this company. See peers.fits."""
    close = [p["ticker"] + (f" (except on {' and '.join(k.lower() for k, m in comps.alike(s.company, p).items() if not m)})" if comps.ticks(s.company, p) < 4 else "")
             for p in load_peers(s, peer_list(s)) if comps.is_close(s.company, p)]
    notes = dcf_setup(s)[2] if can_value(s) is None and not s.is_bank else {}
    return comps.fits(s.is_bank, s.statements, next_growth(s), close, bool(notes.get("young") or notes.get("swing")), own_history(s))


def has_close_peer(s: Stock, standard: bool = False) -> bool:
    """False only when peers loaded and none is a close match."""
    ps = load_peers(s, peer_list(s, standard)) if s.company else []
    return not ps or any(comps.is_close(s.company, p) for p in ps)


MIX_KEYS = {m: f"mix_{m}" for m in METHODS}                # method -> the setting that holds its weight


def mix() -> dict[str, float]:
    """The weights in use, in %."""
    return {m: kept(k, comps.START[m]) for m, k in MIX_KEYS.items()}


def is_insurer(s: Stock) -> bool:
    return s.is_bank and "insurance" in s.company["industry"].lower()


def peer_prices(s: Stock, standard: bool = False) -> tuple[pd.DataFrame, dict[str, int], pd.Series] | None:
    """(the peer table, how many checks each peer passes, their weighted average), or None if fewer than two loaded."""
    ps = load_peers(s, peer_list(s, standard)) if s.company else []
    if len(ps) < 2:
        return None
    df, ticks = comps.peer_table(s.company, ps), {p["ticker"]: comps.votes(s.company, p) for p in ps}
    return df, ticks, comps.typical(df, ticks)          # all missing if fewer than two of them count


def fair_values(s: Stock, standard: bool = False) -> dict[str, float]:
    """Value per share by method. NaN where a method has no answer. standard=True ignores the user's own settings."""
    out = dict.fromkeys(METHODS, float("nan"))
    if can_value(s) is None:
        try:
            if s.is_bank:
                d = bank_defaults(s)
                v = dcf.excess_return_value(d["book"], d["roe"] / 100, d["pay"] / 100, d["ke"] / 100, age=d["age"]) if standard else bank_value(s)
            else:
                v = dcf.value(dcf_inputs(s, standard))
            out["Cash flow model"] = v["per_share"] if v["per_share"] > 0 else float("nan")     # zero means the model can't value it, not that it's free
        except ValueError:
            pass
    peers = peer_prices(s, standard)    # Yahoo gives profit per share in the currency the stock trades in
    if peers:
        out["Peer multiples"] = comps.peer_value(s.company | ({"eps": float("nan")} if recent_loss(s) else {}), peers[2])
    own = own_history(s)
    if own:
        out["Own history"] = own["value"]
    t = (s.analyst.get("targets") or {}).get("mean")
    if ok(t):
        out["Analyst targets"] = float(t)
    return out


def blended(s: Stock, standard: bool = False) -> tuple[float, dict, dict]:
    v = fair_values(s, standard)
    fair, share = comps.blend(v, comps.START if standard else mix())
    return fair, share, v


def low_rate(s: Stock, standard: bool = False) -> bool:
    """Is the discount rate within 2 points of a safe bond's? That comes from a beta near zero, which may not last."""
    return not s.is_bank and can_value(s) is None and dcf_inputs(s, standard).wacc - dcf_rate(s) < .02


def why_low(s: Stock) -> str:
    """Why the discount rate is so low, in half a sentence."""
    debt = 1 - dcf_setup(s)[1]["equity_weight"]
    why = [f"the stock has barely followed the market lately (measured beta {s.beta_raw:.2f})" if abs(s.beta_raw) < .25 else f"the stock moves less than the market (measured beta {s.beta_raw:.2f})"] if s.beta_raw < .75 else []
    why += [f"{debt:.0%} of its money is debt, which costs less than shareholders' money"] if debt > .25 else []
    return "because " + " and ".join(why) if why else f"because bond yields are only {dcf_rate(s):.1%}"


APART = 2.0         # when the methods were further from each other than this many times, the result missed by about 40% more


def fair_note(s: Stock, fair: float, share: dict, values: dict, standard: bool = False) -> tuple[str, list[str]]:
    """How far to trust this fair value: ("opinion", "none", "shaky" or "rough", the reasons, worst first). Summary and Valuation both use it."""
    if share.get("Analyst targets", 0) > .5:
        return "opinion", ["Targets tend to follow the price, so this lands near it whatever the business is worth."]
    used = [values[k] for k in share if values[k] > 0]
    far, too_far = comps.FAR["insurer" if is_insurer(s) else "bank" if s.is_bank else "company"]
    none, shaky, mild = [], [], []
    if not 1 / too_far < fair / s.price < too_far:
        none.append(f"It's {abs(fair / s.price - 1):.0%} {'above' if fair > s.price else 'below'} today's price, which is too far apart to trust.")
    names, mine = peer_list(s, standard), comps.START if standard else mix()
    lonely = "Peer multiples" in share and not has_close_peer(s, standard)
    if not none and lonely and not 1 / far < fair / s.price < far:
        none.append(f"It's {abs(fair / s.price - 1):.0%} {'above' if fair > s.price else 'below'} today's price, and no peer is close enough to back that up.")
    if "Cash flow model" in share and not s.is_bank and dcf_setup(s)[2]["young"]:
        none.append(f"{s.ticker} lost money until recently, so there's too little history to go on.")
    if s.company and names and mine.get("Peer multiples") and "Peer multiples" not in share:
        got = peer_prices(s, standard)
        shaky.append("Peers aren't counted, because an average needs at least two." if len(names) < 2 else
                     "Peers aren't counted, because fewer than two of them are anything like it." if got and got[0]["Forward P/E"].iloc[1:].notna().sum() > 1 else
                     "Yahoo didn't send enough data to compare it with its peers, so they aren't counted.")
    if s.company and not names and mine.get("Peer multiples"):
        shaky.append(f"We have no peers for {s.ticker} yet, so they aren't counted. You can add some on the Peer comparison tab.")
    if "Cash flow model" in share and not s.is_bank and dcf_setup(s)[2]["swing"]:
        shaky.append(f"Its sales jumped this year and analysts expect some of that to reverse. Prices like oil's do that, and nobody can forecast them well.")
    own = values.get("Own history", float("nan"))
    if "Own history" in share and ok(own) and not 1 / comps.DIFFERENT < own / s.price < comps.DIFFERENT:
        shaky.append(f"The stock is much {'cheaper' if own > s.price else 'more expensive'} than it usually is. "
                     + ("Buyers may expect less of it than before, and its old P/E can't show that." if own > s.price else "Buyers may expect more of it than before, or a one-off cost is pulling its latest profit down."))
    if len(used) > 1 and max(used) / min(used) > APART:
        jump = ""
        if "Cash flow model" in share and not s.is_bank and (i := dcf_inputs(s, standard)).margin_now > 0 and i.margin_target > i.margin_now * 1.4:
            jump = f" The DCF counts on its operating margin going from {i.margin_now:.1%} back to {i.margin_target:.1%}."
        shaky.append("The methods disagree a lot." + jump)
    if not none and not 1 / far < fair / s.price < far:
        shaky.append(f"It's unusually far from the price. When we tested this on {'insurers' if is_insurer(s) else 'banks' if s.is_bank else 'other companies'}, 3 in 4 values were closer to it.")
    if "Cash flow model" in share and values["Cash flow model"] > s.price * .9 and low_rate(s, standard):
        (shaky if fair > s.price * 1.1 else mild).append(f"The DCF uses a discount rate of only {dcf_inputs(s, standard).wacc:.1%}, close to a government bond's {dcf_rate(s):.1%}, {why_low(s)}. That pushes it up.")
    if fair > s.price * 1.5 and not none:
        mild.append(f"It's {fair / s.price - 1:.0%} above the price, so buyers see a risk that these methods don't.")
    if lonely:
        mild.append(comps.why_not_close(s.company, load_peers(s, names)))
    return "none" if none else "shaky" if shaky else "rough", [x for x in none + shaky + mild if x]


def trust(s: Stock, fair: float, share: dict, values: dict) -> tuple[str, list[str]]:
    """fair_note, except that the user's own settings can't earn more trust than ours. Leaving out a method adds no evidence."""
    level, why = fair_note(s, fair, share, values)
    if level in ("rough", "shaky") and "fair value" in own_settings(s) and ok((ours := blended(s, standard=True))[0]):
        order = ("rough", "shaky", "none")
        base = fair_note(s, *ours, standard=True)[0]
        if base in order and order.index(base) > order.index(level):
            return "shaky", ["With the default settings it's " + ("shaky too" if base == "shaky" else "not reliable at all") + ", and changing the settings adds no evidence.", *why]
    return level, why


# ------------------------------------------------------------------ scorecard

def weights() -> dict[str, float]:
    return {f: kept(f"w_{f}", d) for f, d in scorecard.STYLES["Balanced"].items()}


def scale(group: str) -> pd.DataFrame:
    """What counts as good for this group of companies, with the user's own numbers on top."""
    t = scorecard.default_scale(group)
    for key, change in st.session_state.get("scale_own", {}).items():
        for col, x in change.items():
            t.loc[key, col] = x
    return t


def own_scale() -> bool:
    """Has the user changed what counts as good?"""
    return bool(st.session_state.get("scale_own"))


def rate_stock(s: Stock, standard: bool = False) -> pd.DataFrame | None:
    """Every metric with its score, on the user's scale or the standard one."""
    if not s.company:
        return None
    return scorecard.rate({**s.company, "div_yield": dividend_yield(s)}, s.statements, s.prices, s.market, s.beta, s.fx, None if standard else scale(scorecard.group_of(s.company)))


def judge(s: Stock) -> tuple[float, str, list[str], int]:
    """The score with the user's weights and scale. See scorecard.judge."""
    return scorecard.judge(scorecard.factor_scores(rate_stock(s)), weights(), scorecard.factor_scores(rate_stock(s, True)) if own_scale() else None)


# ------------------------------------------------------------------ the user's own settings

OWN = ("w_", "f_", "mix_", "dcf_", "bank_", "peers_")       # saved settings that change a result


def own_settings(s: Stock) -> list[str]:
    """Which headline results use the user's own settings instead of ours."""
    base = {}
    if can_value(s) is None:
        base = {f"bank_{k}_{s.ticker}": v for k, v in bank_defaults(s).items() if k in ("roe", "pay", "ke")} if s.is_bank else {f"dcf_{k}_{s.ticker}": v for k, v in dcf_defaults(dcf_setup(s)[0]).items()}
    base[f"peers_{s.ticker}"] = ", ".join(s.peers)
    return [name for name, own in (("score", weights() != scorecard.STYLES["Balanced"] or own_scale()),
                                   ("fair value", mix() != comps.START or any(kept(k, v) != v for k, v in base.items())),
                                   ("forecast", is_custom())) if own]


def reset_own():
    """Back to the starting settings, everywhere."""
    for k in list(st.session_state):
        name = str(k).removeprefix("keep_").removeprefix("saved_")
        if (name != k and name.startswith(OWN)) or str(k).startswith("held_") or str(k).startswith("scale_"):
            del st.session_state[k]


@st.cache_data(ttl=6 * HOUR, show_spinner=False)
def measure_many(sample, tks: tuple, day) -> dict:
    """Raw metrics for many companies: {ticker: (name, group, metrics)}. Slow the first time."""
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
        if not c or f.get("missing") or t not in px or len(px[t]) < 300:
            continue
        mk = m if sample else live_prices(benchmark_for(t)[0])
        fx = 1.0 if c["report_currency"] == c["currency"] else maybe(live_fx, c["report_currency"], c["currency"], default=float("nan"))
        paid = D["dividends"].get(t) if sample else _quiet("dividends", t, live_dividends)
        c = {**c, "div_yield": _yield(c, paid, float(px[t].iloc[-1]), px[t].index[-1])}
        out[t] = (c["name"], scorecard.group_of(c), scorecard.measure(c, f.get("statements"), px[t], mk, adjusted_beta(raw_beta(px[t], mk)), fx))
    bar.empty()
    return out
