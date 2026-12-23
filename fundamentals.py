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


def statement_checks(s: pd.DataFrame, financial: bool = False) -> list[dict]:
    """status: ok / watch / na. Uses the latest year unless it says otherwise."""
    y = s.iloc[:, -1]
    r = ratios(s)
    ry = r.iloc[:, -1]
    out = []

    def add(kind, name, value, ok, good, bad):
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            out.append({"kind": kind, "name": name, "status": "na", "text": "Not enough data."})
        else:
            out.append({"kind": kind, "name": name, "status": "ok" if ok else "watch",
                        "text": good if ok else bad})

    tie = "Do the statements tie together?"
    a, le = y["assets"], y["liabilities"] + y["total_equity"]
    add(tie, "Assets = liabilities + equity", float(a - le), _near(a, le, 0.005),
        "The balance sheet balances.", f"Off by {abs(a - le) / a:.1%} of assets. Likely a data gap.")
    ni, cni = y["net_income"], y["cf_net_income"]
    add(tie, "Profit starts the cash flow statement", float(ni - cni), _near(ni, cni, 0.05),
        "Net income matches on both statements.",
        "Net income differs between statements, often from minority owners or a sold-off division.")
    fx = 0 if math.isnan(y["fx_effect"]) else y["fx_effect"]
    calc = y["cash_begin"] + y["cash_change"]
    ok = _near(calc, y["cash_end"], 0.01) or _near(calc + fx, y["cash_end"], 0.01)
    add(tie, "Opening cash + change = closing cash", float(calc - y["cash_end"]), ok,
        "The year's cash movement adds up.", "The cash roll-forward doesn't add up in this data.")
    add(tie, "Closing cash = balance sheet cash", float(y["cash_end"] - y["cash_bs"]),
        _near(y["cash_end"], y["cash_bs"], 0.05), "Both statements show the same cash.",
        "They differ. Usually restricted cash, which only the cash flow statement includes.")
    if financial:
        return out

    q = "Is the profit real and safe?"
    cc = float(ry["Cash conversion"])
    add(q, "Profit turns into cash", cc, cc >= 0.9, f"${cc:.2f} of operating cash per $1 of profit.",
        f"Only ${cc:.2f} of operating cash per $1 of profit. Find out why.")
    acc = float((y["net_income"] - y["cfo"]) / y["assets"])
    add(q, "Low accruals", acc, acc < 0.05, f"Non-cash profit is {acc:.1%} of assets.",
        f"Non-cash profit is {acc:.1%} of assets. High accruals often fade in later years.")
    ic = float(ry["Interest coverage"])
    add(q, "Can pay its interest", ic, ic >= 4, f"Operating profit covers interest {ic:.0f} times.",
        f"Operating profit covers interest only {ic:.1f} times.")
    nd = float(ry["Net debt / EBITDA"])
    add(q, "Debt is manageable", nd, 0 <= nd < 3 or (nd < 0 and y["ebitda"] > 0),
        "More cash than debt." if nd < 0 else f"Net debt is {nd:.1f} years of EBITDA.",
        f"Net debt is {nd:.1f} years of EBITDA." if y["ebitda"] > 0 else "EBITDA is negative.")
    if s.shape[1] >= 3:
        gm = r.loc["Operating margin"].dropna()
        ch = float(gm.iloc[-1] - gm.iloc[0]) if len(gm) >= 2 else float("nan")
        add(q, "Margins are holding", ch, ch > -0.02,
            f"Operating margin moved {ch * 100:+.1f} points since {gm.index[0].year}." if len(gm) else "",
            f"Operating margin fell {abs(ch) * 100:.1f} points since {gm.index[0].year}." if len(gm) else "")
        sh = s.loc["diluted_shares"].dropna()
        g = float(sh.iloc[-1] / sh.iloc[0] - 1) if len(sh) >= 2 else float("nan")
        add(q, "Not diluting owners", g, g < 0.03,
            f"Share count changed {g:+.1%} since {sh.index[0].year}." if len(sh) else "",
            f"Share count grew {g:.1%} since {sh.index[0].year}, so each slice is smaller." if len(sh) else "")
    return out
