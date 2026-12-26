"""What counts as a good number? Run: python research/scale_study.py [--weights | --check]

With nothing after it: reads every S&P 500 company from Yahoo Finance and saves, for each sector, the number that 9 in 10 companies beat,
the middle one, and the one that beats 9 in 10. The scorecard and the Financials page read them from stockapp/good_numbers.json.
Only these totals are kept, because Yahoo's data may not be republished.

--weights: which mix of qualities gave the most extra return for its risk since 1963, from Ken French's data library.
--check: what the scorecard says about all S&P 500 companies, and how many an odd mix of weights could flatter.
"""
import io
import json
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAVED = ROOT / "research" / "data" / "sp500"            # git-ignored
OUT = ROOT / "stockapp" / "good_numbers.json"
AGENT = {"User-Agent": "research script"}
FEWEST = 12                                             # a sector needs this many companies with the number, or the whole index is used

if not OUT.exists():
    OUT.write_text('{"asof": "", "companies": 0, "groups": {"S&P 500": {"n": 0, "scale": {}, "typical": {}}}}')

from stockapp import data, fundamentals, scorecard as sc  # noqa: E402
from stockapp.dcf import is_financial  # noqa: E402
from stockapp.model import adjusted_beta, raw_beta  # noqa: E402


def tickers() -> list[str]:
    import requests
    page = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=AGENT, timeout=30).text
    return [t.replace(".", "-") for t in pd.read_html(io.StringIO(page))[0]["Symbol"]]


def raw(t: str) -> dict | None:
    """One company's tables, from the last download if there is one."""
    import yfinance as yf
    f = SAVED / f"{t}.pkl"
    if f.exists():
        return pd.read_pickle(f)
    for wait in (0, 5, 20):
        time.sleep(wait)
        try:
            y = yf.Ticker(t)
            got = {"info": y.info, "inc": y.income_stmt, "bal": y.balance_sheet, "cf": y.cashflow}
            if got["info"].get("marketCap"):
                pd.to_pickle(got, f)
                return got
        except Exception:  # noqa: BLE001
            pass
    return None


def measure_all() -> dict[str, tuple[dict, dict, dict]]:
    """{ticker: (company, scorecard numbers, the ratios on the Financials page)}"""
    SAVED.mkdir(parents=True, exist_ok=True)
    names = [f.stem for f in SAVED.glob("*.pkl")] or tickers()
    with ThreadPoolExecutor(4) as ex:
        got = {t: z for t, z in zip(names, ex.map(raw, names)) if z and z.get("info")}
    f = SAVED.parent / "sp500_prices.pkl"
    if not f.exists():
        pd.to_pickle(data.get_many_prices([*got, "SPY"]), f)
    prices = pd.read_pickle(f)
    market = prices["SPY"]
    out = {}
    for t, z in got.items():
        s, c = data.tidy_statements(z["inc"], z["bal"], z["cf"]), data.parse_info(t, z["info"])
        if s is None or t not in prices or len(prices[t]) < 300 or not c["market_cap"] > 0:
            continue
        if c["report_currency"] != c["currency"] or not c["sector"] or c["industry"] == "Insurance Brokers":     # brokers don't insure anything themselves
            continue
        c = data.sound_ratios(c, s)
        c["div_yield"] = c["div_yield"] if np.isfinite(c["div_yield"]) else 0.0
        bank = is_financial(c)
        out[t] = c, sc.measure(c, s, prices[t], market, adjusted_beta(raw_beta(prices[t], market))), fundamentals.key_ratios(c, s, bank)
    return out


def neat(x: float) -> float:
    """Three digits are enough."""
    return float(f"{x:.3g}")


def three(x: pd.Series, higher: bool) -> list[float]:
    """The number 9 in 10 beat, the middle one, and the one that beats 9 in 10. An expected loss counts as the worst P/E."""
    x = x.dropna()
    q = [float(np.quantile(x, p, method="inverted_cdf")) for p in ((.1, .5, .9) if higher else (.9, .5, .1))]
    edge = x[np.isfinite(x)]
    return [neat(v if np.isfinite(v) else edge.min() if higher else edge.max()) for v in q]


def build() -> None:
    got = measure_all()
    group = {t: sc.group_of(c, known=False) for t, (c, _, _) in got.items()}
    lends = (sc.BANKS, sc.INSURERS)
    v, r = (pd.DataFrame({t: x[k] for t, x in got.items()}).T.astype(float) for k in (1, 2))
    groups = {}
    for g in (sc.ALL, *sorted(set(group.values()))):
        who = [t for t in got if g in (sc.ALL, group[t])]
        kind = "bank" if g in lends else "company"
        scale = {}
        for m in sc.METRICS:
            x = v.loc[who, m.key]
            if m.who not in ("all", kind) and g != sc.ALL:
                continue
            x = x[[(group[t] in lends) == (m.who == "bank") or m.who == "all" for t in who]].dropna()
            if len(x) >= FEWEST and (g == sc.ALL or m.factor in sc.BY_SECTOR):
                scale[m.key] = three(x, m.higher)
        typical = {k: neat(x.median()) for k in fundamentals.KEY_RATIOS if fundamentals.KEY_RATIOS[k][4] in ("all", kind) and len(x := r.loc[who, k].dropna()) >= FEWEST}
        groups[g] = {"n": len(who), "scale": scale, "typical": typical}
    OUT.write_text(json.dumps({"asof": str(pd.Timestamp.now().date()), "companies": len(got), "groups": groups}, indent=1) + "\n")
    print(len(got), "companies:", {g: x["n"] for g, x in groups.items()})
    for g, x in groups.items():
        print(g, x)


def flattering(q: pd.Series) -> dict[str, float]:
    """The kindest weights there are: everything on the best quality."""
    return {k: 100 * (k == q.idxmax()) for k in q.index}


def check() -> None:
    rows = []
    for t, (c, v, _) in measure_all().items():
        q = sc.factor_scores(sc.score_metrics(v, is_financial(c), sc.default_scale(sc.group_of(c))))
        if q.notna().sum() < 5:
            continue
        s, word, weak, agree = sc.judge(q, sc.STYLES["Balanced"])
        rows.append({"t": t, "balanced": s, "word": word, "weak": len(weak), "agree": agree, "flattered": sc.judge(q, flattering(q))[1], **{f"q {k}": x for k, x in q.items()}, **sc.styles(q)})
    d = pd.DataFrame(rows).set_index("t")
    print(len(d), "companies. Balanced score, 10th to 90th in 100:", d.balanced.quantile([.1, .25, .5, .75, .8, .85, .9]).round(0).tolist())
    print("With Balanced weights:", d.word.value_counts(normalize=True).round(3).to_dict())
    print("With a weak spot:", f"{(d.weak > 0).mean():.0%}", "Styles that score it", sc.HIGH, "or more:", d.agree.value_counts().sort_index().to_dict())
    kind = d[d.flattered == "High match"]
    print(f"Everything on its best quality: {(d.filter(like='q ').max(axis=1).round() >= sc.HIGH).mean():.0%} score {sc.HIGH} or more, {len(kind)} ({len(kind) / len(d):.0%}) are called a high match, lowest Balanced score {kind.balanced.min():.0f}")
    print("Each style, share scoring", sc.HIGH, "or more:", {n: f"{(d[n].round() >= sc.HIGH).mean():.0%}" for n in sc.STYLES})
    print("High matches:", " ".join(d[d.word == "High match"].sort_values("balanced", ascending=False).index))
    d.to_pickle(SAVED.parent / "scorecard_check.pkl")


# ------------------------------------------------------------------ which qualities paid

FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
SORTS = {"Value": ("Portfolios_Formed_on_E-P", ["Hi 20"]), "Growth": ("Portfolios_Formed_on_INV", ["Hi 20"]), "Profitability": ("Portfolios_Formed_on_OP", ["Hi 20"]),
         "Momentum": ("10_Portfolios_Prior_12_2", ["PRIOR 9", "Hi PRIOR"]), "Stability": ("Portfolios_Formed_on_VAR", ["Lo 20"]), "Income": ("Portfolios_Formed_on_D-P", ["Hi 20"])}


def french(name: str, title: str | None = None) -> pd.DataFrame:
    """One monthly table from Ken French's library, as returns."""
    import requests
    z = zipfile.ZipFile(io.BytesIO(requests.get(f"{FRENCH}{name}_CSV.zip", headers=AGENT, timeout=90).content))
    lines = z.read(z.namelist()[0]).decode("latin1").replace("\r", "").split("\n")
    at = next(k for k, x in enumerate(lines) if (title in x and "Monthly" in x) if title) + 1 if title else next(k for k, x in enumerate(lines) if x.startswith(",Mkt"))
    rows = []
    for x in lines[at + 1:]:
        if not re.match(r"^\d{6},", x):
            break
        rows.append(x.split(","))
    d = pd.DataFrame(rows, columns=["month", *(c.strip() for c in lines[at].split(",")[1:])]).set_index("month").astype(float)
    d.index = pd.PeriodIndex(d.index, freq="M")
    return d.replace([-99.99, -999], np.nan) / 100


def weights() -> None:
    from scipy.optimize import minimize
    f = french("F-F_Research_Data_5_Factors_2x3")
    x = pd.DataFrame({q: french(n, "Value Weight")[c].mean(axis=1) for q, (n, c) in SORTS.items()}).join(f[["Mkt-RF", "RF"]]).dropna()
    qs, k = list(SORTS), len(SORTS)
    for a, b in (("1963-07", "1994-12"), ("1995-01", "2030-12"), ("1963-07", "2030-12")):
        y = x.loc[a:b]
        over, m = y[qs].sub(y["RF"], axis=0), y["Mkt-RF"]
        extra = over - np.outer(m, over.apply(lambda s: np.cov(s, m)[0, 1] / m.var()))         # what their market risk doesn't explain
        mu, cov = extra.mean() * 12, extra.cov() * 12
        gain = lambda w, r: float(w @ r / np.sqrt(w @ cov @ w))  # noqa: E731
        best = lambda r: minimize(lambda w: -gain(w, r), np.ones(k) / k, bounds=[(0, 1)] * k, constraints={"type": "eq", "fun": lambda w: w.sum() - 1}).x  # noqa: E731
        careful = best(mu * .5 + mu.mean() * .5)        # halfway to "all the same", because the past flatters its own winners
        print(f"{y.index[0]} to {y.index[-1]}. Extra return a year:", {q: f"{v:+.1%} (t {v / 12 / extra[q].std() * len(y) ** .5:.1f})" for q, v in mu.items()})
        print("   best mix:", {q: f"{w:.0%}" for q, w in zip(qs, best(mu))}, "careful:", {q: f"{w:.0%}" for q, w in zip(qs, careful)})
        ours = np.array([sc.STYLES["Balanced"][q] for q in qs], float)
        print(f"   extra return for each 1% of risk: best {gain(best(mu), mu):.2f}, careful {gain(careful, mu):.2f}, our Balanced {gain(ours, mu):.2f}, all the same {gain(np.ones(k), mu):.2f}")


if __name__ == "__main__":
    {"--weights": weights, "--check": check}.get(sys.argv[-1], build)()
