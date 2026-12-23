# Stock Analyzer

Value a company, see the likely range of its future price, and check how often those ranges were right.
Every weight in the analysis can be changed to match what matters to you, and every term has an ⓘ that explains it.

Free data only: Yahoo Finance (through `yfinance`) and the Bank of Canada. No API keys.

> For learning. Not financial advice, and it never tells you to buy or sell.

![Scorecard page with sample data](docs/scorecard.png)

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

| Command | What it does |
|---|---|
| `python check_data.py AAPL RY.TO` | Checks that live data is coming through |
| `python run_backtest.py` | Full 50-stock test, writes `results/report.md` |
| `python -m pytest` | Runs the tests (no internet needed) |

If Yahoo is limiting requests, wait a few minutes or switch to **Sample companies** in Settings.

## Pages

| Page | What it answers |
|---|---|
| Summary | The main answers and key numbers on one screen |
| Scorecard | How well does this company fit **your** priorities? Set seven weights, pick a style, rank all 50 companies |
| Financials | Do the three statements agree, and does profit turn into cash? |
| Valuation | DCF, peer multiples and analyst targets, blended with **your** weights. Sensitivity tables, scenarios, reverse DCF |
| Forecast | What range of prices is likely? Change what drives it, then test **your** formula against the standard one |
| Track record | Did past ranges hold? Did the stock beat the index? Does learning from mistakes help? |
| Method | Every input and its source, the formulas, limits and data checks |
| Learn | A seven-step course, three calculators and the full glossary |

Share a stock with a link: add `?ticker=AAPL` to the address.

## How the forecast works

This is the standard formula. Each part can be changed on the Forecast page.

1. **Direction: CAPM.** Expected return = 10-year bond yield + beta × equity risk premium. Beta is 2 years of weekly
   returns against the S&P 500 (or S&P/TSX for `.TO` tickers), adjusted toward 1. The premium is Aswath Damodaran's
   published estimate, using the figure known at the time of each forecast.
2. **Bumpiness: GARCH(1,1).** Volatility starts from today's conditions and drifts back to its long-run average.
3. **Shocks: filtered historical simulation.** Random moves are redrawn from the stock's own past, so extremes
   happen as often as they really did. Earnings days get larger shocks, sized from past report days.

## How it tests itself

- **Accuracy score.** An 80% range should catch the real price 80% of the time. The app reports what it actually caught.
  A *range score* penalises lazy, wide ranges.
- **Nothing from the future.** Each forecast only sees data up to its date. Results released after the close count from the next
  day. Tests rewrite all later data and confirm the forecast doesn't change.
- **Fair benchmark.** Every comparison is against holding the index with dividends included.
- **Learning is judged on unseen data.** Corrections come from the older 60% of tests and are scored on the newer 40%. They're
  only used if they helped there. The app reports it when they don't.
- **Honest error bars.** Stocks move together, so confidence intervals resample whole dates, not single forecasts.

## Results

Run `python run_backtest.py` and paste the accuracy table here.

## Known limits

- **Survivorship bias.** The list is today's 50 largest companies, which did well by definition.
- **Fundamentals aren't backtested.** Free sources show restated figures, not what was first published.
- **The scorecard isn't backtested**, for the same reason. It organises your thinking and doesn't predict prices.
- **Yahoo's data is unofficial** and sometimes missing or wrong. The Method page runs basic checks.
- **Update `stockapp/market.py` each January** with the new equity risk premium.

## Code map

```
app.py                    navigation, stock picker, page header
views/                    one file per page
loaders.py                cached downloads and the user's settings
ui.py                     shared look and info circles
stockapp/scorecard.py     the weighted scorecard
stockapp/model.py         CAPM + GARCH + shocks = the forecast
stockapp/volatility.py    GARCH fitting
stockapp/backtest.py      accuracy score, index comparison, portfolio test
stockapp/learn.py         learning from mistakes, weak spots
stockapp/dcf.py           DCF, scenarios, reverse DCF, bank model
stockapp/fundamentals.py  three-statement checks and ratios
stockapp/peers.py         comparable companies
stockapp/risk.py          VaR, drawdown, Sharpe, alpha and beta
stockapp/market.py        equity risk premium table
stockapp/data.py          Yahoo and Bank of Canada, currency handling, data checks
stockapp/glossary.py      the text behind every info circle
stockapp/lessons.py       course and limits
```
