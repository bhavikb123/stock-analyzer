"""The full 50-stock test from the command line. Writes results/report.md for your README.

    python run_backtest.py                      real data, 1 month ahead
    python run_backtest.py --horizon 63         3 months ahead
    python run_backtest.py --demo               invented data, no internet
"""
import argparse
from pathlib import Path

from stockapp import backtest as bt
from stockapp import learn
from stockapp.tickers import TOP_50


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horizon", type=int, default=21, help="trading days ahead (21 = 1 month)")
    ap.add_argument("--tickers", nargs="*", default=TOP_50)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    if a.demo:
        from stockapp.synthetic import fake_universe
        u = fake_universe()
        px, em, m, r = u["prices"], u["earnings"], u["market"], u["rates"]
    else:
        from stockapp import data
        print("Downloading prices, earnings dates and bond yields...")
        px, m, r = data.get_many_prices(a.tickers), data.get_prices("SPY"), data.get_rates(False)
        em = {t: data.get_earnings(t) for t in px}
    df = bt.backtest(px, m, a.horizon, 1260, em, r, progress=lambda f, t: print(f"  {f:4.0%} {t:8}", end="\r"))
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    df.to_csv(out / "forecasts.csv", index=False)
    new, old = bt.score_range(df), bt.score_range(df, "tb")

    def row(n, s):
        return (f"| {n} | {s['coverage']:.1%} | {s['ci'][0]:.1%} to {s['ci'][1]:.1%} | {s['below']:.1%} | {s['above']:.1%} "
                f"| {s['width']:.1%} | {s['score']:.4f} |")
    head = "| | Landed inside (goal 80%) | 95% interval | Below | Above | Average width | Range score |\n|---|---|---|---|---|---|---|"
    L = ["# Backtest report", "", "**INVENTED DEMO DATA**" if a.demo else "Data: Yahoo Finance.",
         f"{new['n']:,} forecasts, {len(px)} stocks, {new['dates']} dates ({df['asof'].min():%b %Y} to {df['end'].max():%b %Y}), "
         f"{a.horizon} trading days ahead.", "", "## Accuracy score", "", head, row("This tool", new), row("Textbook formula", old),
         "", "Range score: width plus a penalty for misses. Lower is better.", "", "## Where the assumptions break", "",
         learn.weak_spots(df).to_markdown(index=False, floatfmt=".1%")]
    try:
        lr, lc = learn.learn_range(df), learn.learn_calls(df, a.horizon)
        L += ["", "## Learning from wrong calls (judged only on newer, unseen data)", "", head,
              row("Before", lr["before"]), row(f"After ({lr['scale_tested']:.2f}x width)", lr["after"]), "",
              f"Used for today's forecast: {'yes' if lr['helped'] else 'no, it did not clearly help'}.", "",
              f"Beating the index: fixed rule {lc['rule']['accuracy']:.1%}, learned {lc['learned']['accuracy']:.1%} "
              f"(95% interval {lc['learned']['ci'][0]:.1%} to {lc['learned']['ci'][1]:.1%}).", "",
              lc["portfolio"]["stats"].rename(index={"Calls": "Stocks it picked"}).to_markdown(floatfmt=".1%")]
    except ValueError as e:
        L += ["", f"Learning skipped: {e}."]
    L += ["", "Survivorship bias: the list is today's largest companies, so compare with \"All stocks\", not only the index."]
    (out / "report.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L), f"\n\nSaved to {out.resolve()}")


if __name__ == "__main__":
    main()
