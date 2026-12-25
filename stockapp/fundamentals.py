"""Three-statement checks: do the income statement, balance sheet and cash flow agree with each
other, and is the profit backed by cash?"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def ratios(s: pd.DataFrame) -> pd.DataFrame:
    """Ratios by fiscal year. Rows are ratios, columns are years."""
    g = s.loc
    fcf = g["cfo"] + g["capex"]                     # capex is stored as a negative number
    invested = g["equity"] + g["debt"].fillna(0) - g["cash_inv"].fillna(0)
    tax = (g["tax"] / g["pretax"]).clip(0.0, 0.35).fillna(0.21)
    out = pd.DataFrame({
        "Revenue growth": g["revenue"].pct_change(fill_method=None),
        "Gross margin": g["gross_profit"] / g["revenue"],
        "Operating margin": g["op_income"] / g["revenue"],
        "Net margin": g["net_income"] / g["revenue"],
        "Free cash flow": fcf, "FCF margin": fcf / g["revenue"],
        "Cash conversion": (g["cfo"] / g["net_income"]).where(g["net_income"] > 0),
        "ROIC": (g["op_income"] * (1 - tax) / invested).where(invested > 0),
        "Interest coverage": g["ebit"] / g["interest"].abs().replace(0, np.nan),
        "Net debt / EBITDA": (g["debt"] - g["cash_inv"]) / g["ebitda"],
        "Diluted shares": g["diluted_shares"],
        "Stock pay / revenue": g["sbc"] / g["revenue"],
    })
    return out.T


def _near(a, b, tol):
    return abs(a - b) <= tol * max(abs(a), abs(b), 1.0)


TIE = "Do the statements tie together?"
MATTERS = "What an investor should know"


def statement_checks(s: pd.DataFrame, financial: bool = False, needed_return: float = float("nan")) -> list[dict]:
    """Two kinds: do the statements tie together (bookkeeping), and the few things that matter to an owner.
    status: ok / watch / na. Uses the latest year unless it says otherwise. `needed_return` is a bank's cost of equity."""
    y = s.iloc[:, -1]
    r = ratios(s)
    ry = r.iloc[:, -1]
    out = []

    def add(kind, name, value, ok, good, bad, why=""):
        known = value is not None and math.isfinite(value)
        out.append({"kind": kind, "name": name, "status": "na" if not known else "ok" if ok else "watch",
                    "text": "Not enough data." if not known else good if ok else bad, "why": why})

    a, le = y["assets"], y["liabilities"] + y["total_equity"]
    add(TIE, "Assets = liabilities + equity", float(a - le), _near(a, le, 0.005),
        "The balance sheet balances.", f"Off by {abs(a - le) / a:.1%} of assets. Likely a data gap.")
    ni, cni = y["net_income"], y["cf_net_income"]
    add(TIE, "Profit starts the cash flow statement", float(ni - cni), _near(ni, cni, 0.05),
        "Net income matches on both statements.",
        "Net income differs between statements, often from minority owners or a sold-off division.")
    fx = 0 if math.isnan(y["fx_effect"]) else y["fx_effect"]
    calc = y["cash_begin"] + y["cash_change"]
    ok = _near(calc, y["cash_end"], 0.01) or _near(calc + fx, y["cash_end"], 0.01)
    add(TIE, "Opening cash + change = closing cash", float(calc - y["cash_end"]), ok,
        "The year's cash movement adds up.", "The cash roll-forward doesn't add up in this data.")
    add(TIE, "Closing cash = balance sheet cash", float(y["cash_end"] - y["cash_bs"]),
        _near(y["cash_end"], y["cash_bs"], 0.05), "Both statements show the same cash.",
        "They differ. Usually restricted cash, which only the cash flow statement includes.")

    if financial:
        roe = float(y["net_income"] / s.loc["equity"].iloc[-2:].mean())
        if math.isfinite(needed_return):
            add(MATTERS, "Return on equity", roe, roe >= needed_return, f"It earns {roe:.1%} a year on its owners' money. They need about {needed_return:.1%}.",
                f"It earns {roe:.1%} a year on its owners' money, below the {needed_return:.1%} they need.", "A bank only adds value when it earns more on its owners' money than they could get elsewhere for the same risk.")
    else:
        cc = float(ry["Cash conversion"])
        add(MATTERS, "Cash behind the profit", cc, cc >= 0.9, f"${cc:.2f} of operating cash per $1 of profit.",
            f"Only ${cc:.2f} of operating cash per $1 of profit.", "Profit includes judgement calls. Cash is harder to dress up, so the two should be close.")
        nd, ic = float(ry["Net debt / EBITDA"]), float(ry["Interest coverage"])
        covered = f" Profit covers its interest {ic:.0f} times." if math.isfinite(ic) and ic >= 1 else " Profit doesn't cover its interest." if math.isfinite(ic) else ""
        low = nd < 3 and y["ebitda"] > 0 and not ic < 4
        text = ("It has more cash than debt." if nd < 0 else f"Net debt is {nd:.1f} years of EBITDA.") if y["ebitda"] > 0 else "EBITDA is negative, so debt can't be paid from earnings."
        add(MATTERS, "Debt", nd, low, text + covered, text + covered, "Lenders get paid before shareholders. Under 3 years of EBITDA, with interest covered 4 times, is usually comfortable.")
        m = r.loc["Operating margin"].dropna()
        ch = float(m.iloc[-1] - m.iloc[0]) if len(m) >= 3 else float("nan")
        add(MATTERS, "Margins", ch, ch > -0.02, f"Operating margin moved {ch * 100:+.1f} points since {m.index[0].year}." if len(m) else "",
            f"Operating margin fell {abs(ch) * 100:.1f} points since {m.index[0].year}." if len(m) else "", "A falling margin often means rivals are forcing prices down or costs are rising.")
    sh = s.loc["diluted_shares"].dropna()
    g = float(sh.iloc[-1] / sh.iloc[0] - 1) if len(sh) >= 3 else float("nan")
    since = f" since {sh.index[0].year}." if len(sh) else ""
    add(MATTERS, "Share count", g, g < 0.03, (f"It has {abs(g):.1%} fewer shares{since}" if g < 0 else f"Share count grew only {g:.1%}{since}"),
        f"Share count grew {g:.1%}{since}", "More shares means each one owns less of the company. Fewer means yours owns more.")
    return out


def beta_parts(prices: pd.Series, market: pd.Series, weeks: int = 104) -> dict | None:
    """The same beta as model.raw_beta, split up: correlation x (stock volatility / market volatility)."""
    df = np.log(pd.concat([prices, market], axis=1, join="inner").dropna()).iloc[-(weeks * 5 + 1):]
    r = (df - df.shift(5)).dropna().to_numpy()
    if len(r) < 200:
        return None
    a, b = r.std(axis=0, ddof=1) * np.sqrt(52)
    c = float(np.corrcoef(r[:, 0], r[:, 1])[0, 1])
    return {"correlation": c, "stock": float(a), "market": float(b), "beta": float(c * a / b)}


def after_reports(earnings: pd.DataFrame | None, prices: pd.Series) -> pd.DataFrame:
    """Each past report with the share price's move on the first day that could react to it."""
    need = {"eps_estimate", "eps_reported", "surprise_pct"}
    if earnings is None or not need <= set(earnings):
        return pd.DataFrame()
    d = earnings.dropna(subset=["surprise_pct"]).copy()
    d["move"] = prices.pct_change().reindex(d.index)
    return d
