"""Made-up companies for the sample mode and tests. No real company's numbers appear here."""
from __future__ import annotations

import numpy as np
import pandas as pd

_A = ["Maple", "Harbour", "Cedar", "Summit", "Prairie", "Northern", "Granite", "Juniper", "Falcon", "Lakeside"]
_B = [("Robotics", "Technology", "Software"), ("Foods", "Consumer Defensive", "Packaged Foods"),
      ("Health", "Healthcare", "Medical Devices"), ("Bank", "Financial Services", "Banks - Diversified"),
      ("Energy", "Energy", "Oil & Gas Integrated")]
TICKERS = [f"DEMO{k + 1:02d}" for k in range(50)]
END = "2026-12-21"


def _garch(n, vol, rng, alpha=0.08, beta=0.90, df=5):
    """Returns with volatility clustering and fat tails, like real ones."""
    lv = vol**2 / 252
    z = rng.standard_t(df, n) / np.sqrt(df / (df - 2))
    v, r = lv, np.empty(n)
    for t in range(n):
        r[t] = np.sqrt(v) * z[t]
        v = min(lv * (1 - alpha - beta) + alpha * r[t] ** 2 + beta * v, 30 * lv)
    return r


def fake_market(n=2520, seed=0) -> pd.Series:
    r = 0.085 / 252 - 0.5 * 0.16**2 / 252 + _garch(n, 0.16, np.random.default_rng(seed))
    return pd.Series(400 * np.exp(np.cumsum(r)), index=pd.bdate_range(end=END, periods=n), name="INDEX")


def fake_stock(market: pd.Series, seed: int, beta=1.0, vol=0.25, s0=100.0, earnings_mult=3.0):
    """(prices, earnings) tied to the market, with bigger moves on earnings days."""
    rng, n = np.random.default_rng(seed), len(market)
    m = np.log(market).diff().fillna(0).to_numpy()
    own = _garch(n, vol, rng)
    first = int(rng.integers(5, 60))
    days = np.arange(first, n, 65)
    own[days] *= earnings_mult
    drift = (1 - beta) * 0.04 / 252 - 0.5 * vol**2 / 252
    px = pd.Series(s0 * np.exp(np.cumsum(drift + beta * m + own)), index=market.index)
    est = np.round(rng.uniform(0.8, 2.5, len(days)), 2)
    rep = np.round(est * (1 + rng.normal(0.03, 0.07, len(days))), 2)
    e = pd.DataFrame({"eps_estimate": est, "eps_reported": rep}, index=market.index[days])
    e["surprise_pct"] = (e["eps_reported"] / e["eps_estimate"] - 1) * 100
    nxt = e.index[-1] + pd.Timedelta(days=91)
    while nxt <= market.index[-1]:
        nxt += pd.Timedelta(days=91)
    e.loc[nxt] = [est[-1], np.nan, np.nan]
    e["report_date"] = e.index
    return px, e


def fake_statements(seed: int, financial=False) -> pd.DataFrame:
    """Four years of statements that tie together exactly."""
    rng = np.random.default_rng(seed + 500)
    rev, g = float(rng.uniform(8e9, 9e10)), float(rng.uniform(0.02, 0.16))
    gm, om = float(rng.uniform(0.35, 0.75)), float(rng.uniform(0.12, 0.32))
    shares, cash = float(rng.uniform(4e8, 3e9)), rev * 0.15
    debt, equity = rev * float(rng.uniform(0.1, 0.6)), rev * float(rng.uniform(0.4, 0.9))
    cols = {}
    for y in (2022, 2023, 2024, 2025):
        rev *= 1 + g + rng.normal(0, 0.015)
        op = rev * (om + rng.normal(0, 0.008))
        intr, da = debt * 0.045, rev * 0.05
        pre = op - intr
        tax = pre * 0.21
        ni, sbc = pre - tax, rev * 0.03
        cfo, capex = ni + da + sbc - rev * 0.01, -rev * 0.07
        change = (cfo + capex) * 0.2
        begin, cash = cash, cash + change
        equity += ni * 0.4
        assets = rev * 1.8 + equity
        cols[pd.Timestamp(f"{y}-12-31")] = {
            "revenue": rev, "gross_profit": rev * gm, "op_income": op, "ebit": op, "ebitda": op + da,
            "interest": intr, "pretax": pre, "tax": tax, "net_income": ni, "ni_common": ni, "diluted_shares": shares,
            "assets": assets, "liabilities": assets - equity, "total_equity": equity, "equity": equity,
            "minority": 0.0, "preferred": 0.0, "current_assets": rev * .4, "current_liabilities": rev * .25, "debt": debt, "goodwill": 0.0, "cash_bs": cash, "cash_inv": cash * 1.3,
            "cf_net_income": ni, "cfo": cfo, "capex": capex, "sbc": sbc, "cash_change": change,
            "div_paid": -.35 * ni, "div_all": -.35 * ni, "buybacks": -.25 * ni, "fx_effect": 0.0, "cash_begin": begin, "cash_end": cash}
        shares *= 0.99
    return pd.DataFrame(cols)


def fake_company(k: int, price: float, s: pd.DataFrame) -> dict:
    rng = np.random.default_rng(k + 900)
    kind, sector, industry = _B[k % 5]
    y, prev = s.iloc[:, -1], s.iloc[:, -2]
    pe = float(rng.uniform(14, 32))
    shares = float(y["net_income"] * pe / price)
    eps = float(y["net_income"] / shares)
    return {"ticker": TICKERS[k], "name": f"{_A[k // 5]} {kind} (made up)", "sector": sector,
            "industry": industry, "exchange": "Demo", "currency": "USD", "report_currency": "USD",
            "summary": "An invented company for trying the app offline.", "price": price,
            "market_cap": price * shares, "shares": shares, "eps": eps, "eps_fwd": eps * 1.09,
            "pe": pe, "pe_fwd": pe / 1.09, "ps": price * shares / y["revenue"],
            "pb": price * shares / y["equity"],
            "ev": float(price * shares + y["debt"] - y["cash_inv"]),
            "ev_ebitda": float((price * shares + y["debt"] - y["cash_inv"]) / y["ebitda"]),
            "gross_margin": float(y["gross_profit"] / y["revenue"]),
            "op_margin": float(y["op_income"] / y["revenue"]),
            "net_margin": float(y["net_income"] / y["revenue"]),
            "rev_growth": float(y["revenue"] / prev["revenue"] - 1),
            "growth_next": float(y["revenue"] / prev["revenue"] - 1) * .9,
            "roe": float(y["net_income"] / y["equity"]), "div_yield": 0.35 / pe, "payout": 0.35,
            "high52": np.nan, "low52": np.nan}


def fake_dividends(k: int, days: pd.DatetimeIndex, rate: float) -> pd.Series:
    """Quarterly dividends that end at `rate` a year. The energy companies cut theirs once."""
    grow = 1 + (k % 7 + 3) / 100
    ex = pd.date_range(days[0] + pd.Timedelta(days=20 + k), days[-1], freq="91D")
    x = pd.Series([round(rate / 4 / grow ** (ex[-1].year - d.year), 2) for d in ex], index=ex)
    if k % 5 == 4:
        x[x.index.year < ex[-1].year - 3] *= 1.8
    return x


def fake_targets(px: pd.Series, k: int) -> pd.DataFrame:
    """Twelve made-up firms that each set a new target about every quarter."""
    rng, out = np.random.default_rng(k + 1300), []
    for j in range(12):
        was = np.nan
        for i in range(300 + 5 * j, len(px), 65):
            now = float(np.round(px.iloc[i] * (1.09 + rng.normal(0, .08)), 0))
            out.append({"date": px.index[i], "firm": f"Example Bank {j + 1}", "rating": "Buy" if now > px.iloc[i] * 1.05 else "Hold", "target": now, "was": was})
            was = now
    return pd.DataFrame(out).sort_values("date", ascending=False, ignore_index=True)


def fake_universe(n: int = 50, seed: int = 0) -> dict:
    market = fake_market(seed=seed)
    rng = np.random.default_rng(seed + 1)
    prices, earnings, statements, company, analyst, dividends = {}, {}, {}, {}, {}, {}
    for k in range(n):
        tk = TICKERS[k]
        px, e = fake_stock(market, seed + 10 + k, float(rng.uniform(0.6, 1.4)),
                           float(rng.uniform(0.16, 0.36)), float(rng.uniform(30, 200)))
        prices[tk], earnings[tk] = px, e
        statements[tk] = fake_statements(seed + k)
        c = fake_company(k, float(px.iloc[-1]), statements[tk])
        c["high52"], c["low52"] = float(px.iloc[-252:].max()), float(px.iloc[-252:].min())
        if k % 5 == 2:                                       # the health companies pay nothing
            c["div_yield"], c["payout"] = np.nan, 0.0
            statements[tk].loc[["div_paid", "div_all"]] = 0.0
            dividends[tk] = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        else:
            each = max(.01, round(c["div_yield"] * c["price"] / 4, 2))
            c["div_yield"] = each * 4 / c["price"]
            dividends[tk] = fake_dividends(k, px.index, each * 4)
        company[tk] = c
        p = c["price"]
        now = {"strongBuy": 6, "buy": 12, "hold": 9, "sell": 1, "strongSell": 1}
        rev, eps = float(statements[tk].loc["revenue"].iloc[-1]), c["eps"]
        g = c["rev_growth"] * 0.9
        analyst[tk] = {"ratings": now,
                       "ratings_history": [{"months_ago": m, **now, "buy": 12 - m, "hold": 9 + m} for m in range(4)],
                       "estimates": {n: {"0y": {"avg": x * (1 + g), "low": x * (1 + g * .7), "high": x * (1 + g * 1.4), "growth": g, "numberOfAnalysts": 24.0},
                                         "+1y": {"avg": x * (1 + g) ** 2, "low": x * (1 + g * .6) ** 2, "high": x * (1 + g * 1.5) ** 2, "growth": g, "numberOfAnalysts": 24.0}}
                                     for n, x in (("revenue", rev), ("eps", eps))},
                       "changes": [{"date": px.index[-6 - 9 * j], "firm": f"Example Bank {j + 1}", "rating": x, "target": p * a, "was": p * b}
                                   for j, (x, a, b) in enumerate((("Buy", 1.15, 1.1), ("Hold", 1.02, 1.05), ("Buy", 1.2, 1.12)))],
                       "firms": fake_targets(px, k),
                       "targets": {"low": p * 0.8, "mean": p * 1.09, "median": p * 1.1, "high": p * 1.4},
                       "growth": c["rev_growth"] * 0.9, "n_analysts": 24.0}
    rates = pd.Series(0.042, index=market.index)
    move = np.random.default_rng(seed + 2)
    factors = pd.DataFrame({"market": market.pct_change().fillna(0) - rates / 252, **{n: move.normal(m / 252, .006, len(market)) for n, m in (("size", .015), ("value", .035), ("momentum", .07))},
                            "safe": rates / 252})
    return {"prices": prices, "factors": factors, "earnings": earnings, "statements": statements, "company": company, "dividends": dividends,
            "analyst": analyst, "market": market, "rates": rates,
            "peers": {tk: [t for j, t in enumerate(TICKERS[:n]) if j % 5 == k % 5 and j != k][:4]
                      for k, tk in enumerate(TICKERS[:n])}}
