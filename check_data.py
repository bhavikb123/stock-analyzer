"""Is live data working? Run this first if something shows n/a:  python check_data.py AAPL RY.TO"""
import math
import sys

from stockapp import data
from stockapp.tickers import benchmark_for, is_canadian


def main():
    for tk in sys.argv[1:] or ["AAPL", "JPM", "RY.TO"]:
        print(f"\n{tk}")

        def line(name, fn):
            try:
                v = fn()
                print(f"  {'OK  ' if v else 'NONE'} {name}: {v or 'nothing returned'}")
            except Exception as e:  # noqa: BLE001
                print(f"  FAIL {name}: {e}")
        line("prices", lambda: (lambda p: f"{len(p)} days to {p.index[-1]:%Y-%m-%d}")(data.get_prices(tk)))
        line("benchmark", lambda: f"{benchmark_for(tk)[0]}, {len(data.get_prices(benchmark_for(tk)[0]))} days")
        line("bond yield", lambda: (lambda r: r is not None and f"{r.iloc[-1]:.2%}")(data.get_rates(is_canadian(tk))))

        def company():
            c = data.get_company(tk)
            miss = [k for k, v in (c or {}).items() if isinstance(v, float) and not math.isfinite(v)]
            return c and f"{c['name']}, missing: {', '.join(miss) or 'nothing'}"
        line("company", company)

        def statements():
            s = data.get_statements(tk)
            return s is not None and f"{s.shape[1]} years, missing in latest: {', '.join(s.index[s.iloc[:, -1].isna()]) or 'nothing'}"
        line("statements", statements)
        line("earnings", lambda: (lambda e: e is not None and f"{len(e)} dates")(data.get_earnings(tk)))
        line("analysts", lambda: ", ".join(k for k, v in data.get_analyst(tk).items() if v is not None and v == v))


if __name__ == "__main__":
    main()
