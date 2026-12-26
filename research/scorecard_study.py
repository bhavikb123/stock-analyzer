"""How much can a user's own weights flatter a company? Run: python research/scorecard_study.py

For each listed company it finds the mix of weights that gives the highest score, and counts how often that mix would be called
a high match under each of the scorecard's rules. Only totals are kept, because Yahoo's data may not be republished.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import loaders  # noqa: E402
from stockapp import scorecard as sc  # noqa: E402
from stockapp.data import get_many_prices, get_prices  # noqa: E402
from stockapp.dcf import is_financial  # noqa: E402
from stockapp.model import adjusted_beta, raw_beta  # noqa: E402
from stockapp.tickers import NAMES, PEERS, benchmark_for  # noqa: E402


def best_mix(factors) -> dict[str, float]:
    """The most flattering weights allowed: as much as possible on the best quality, then on the next one."""
    left, out = 100, dict.fromkeys(factors.index, 0)
    for q in factors.sort_values(ascending=False).index:
        out[q] = min(sc.MAX_WEIGHT, left)
        left -= out[q]
    return out


def facts(tk):
    for _ in range(2):              # Yahoo sometimes refuses the first try
        try:
            f = loaders._fetch_facts(tk)
            if not f["missing"]:
                return tk, f
        except Exception:  # noqa: BLE001
            pass
    return tk, None


def judge_all(got: dict, prices: dict, index: dict) -> list[dict]:
    rows = []
    for tk, f in got.items():
        c, m = f["company"], index[benchmark_for(tk)[0]]
        fx = 1.0 if c["report_currency"] == c["currency"] else loaders.live_fx(c["report_currency"], c["currency"])
        q = sc.factor_scores(sc.rate(c, f["statements"], prices[tk], m, adjusted_beta(raw_beta(prices[tk], m)), fx))
        top, word, weak, agree = sc.judge(q, best_mix(q))
        rows.append({"ticker": tk, "free": q.max(), "capped": top, "weak": bool(weak), "agree": agree, "word": word, "balanced": sc.styles(q)["Balanced"]})
    return rows


if __name__ == "__main__":
    tickers = list(dict.fromkeys([*NAMES, *(t for t in PEERS if t.endswith(".TO"))]))
    with ThreadPoolExecutor(4) as ex:
        got = {t: f for t, f in ex.map(facts, tickers) if f}
    index = {b: get_prices(b) for b in {benchmark_for(t)[0] for t in got}}
    rows = judge_all(got, get_many_prices(list(got)), index)
    capped = [r for r in rows if round(r["capped"]) >= sc.HIGH]
    no_weak = [r for r in capped if not r["weak"]]
    high = [r for r in rows if r["word"] == "High match"]
    print(f"{len(rows)} companies. Some mix could make a high match of:")
    print(f"  no limits: {sum(round(r['free']) >= sc.HIGH for r in rows)}")
    print(f"  no quality over {sc.MAX_WEIGHT}%: {len(capped)}")
    for text, x in (("and no weak spot", no_weak), (f"and {sc.AGREE} of 6 styles agree", high)):
        print(f"  {text}: {len(x)}, lowest Balanced score {min(r['balanced'] for r in x):.0f}")
