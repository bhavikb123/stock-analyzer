# Stock Analyzer

Value a company, see the likely range of its future price, and check how often those ranges were right.
Every weight in the analysis can be changed to match what matters to you, and every term has an ⓘ that explains it.

Free data only: Yahoo Finance (through `yfinance`) and the Bank of Canada. No API keys.

> For learning. Not financial advice, and it never tells you to buy or sell.

![Scorecard page with sample data](docs/scorecard.png)

![A one-page thesis exported from the tool, with an invented company](docs/thesis.png)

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
| Valuation | What is a share worth? Three methods blended with **your** weights, a reason for every starting number, and what today's price assumes |
| Forecast | What range of prices is likely in a year, how often was that right, and what do analysts expect? Change the formula and test **yours** |
| Track record | Did past ranges hold? Was the chance of ending higher honest? Did the stock beat the index? Does learning from mistakes help? |
| Thesis | What is **your** case? You write the argument, the tool adds the numbers, and it exports as a one-page report |
| Method | Every input and its source, the formulas, limits and data checks |
| Learn | A seven-step course, practice on real past prices with the name and date hidden, three calculators and the full glossary |

Share a stock with a link: add `?ticker=AAPL` to the address.

## How the forecast works

This is the standard formula. Each part can be changed on the Forecast page.

1. **Direction: CAPM.** Expected return = 10-year bond yield + beta × equity risk premium. Beta is 2 years of weekly
   returns against the S&P 500 (or S&P/TSX for `.TO` tickers), adjusted toward 1. The premium is Aswath Damodaran's
   published estimate, using the figure known at the time of each forecast.
2. **Swings: a weighted mix.** 50% the stock's last 3 months, 20% its last year and 30% a typical large stock (32% a year).
   Recent swings say the most, and unusual ones tend to fade.
3. **Futures: 5,000 simulations.** Daily moves are redrawn from the stock's own past, so extremes happen as often as they
   really did. Earnings days get larger moves, sized from past report days.

The weights were chosen on forecasts made from 1996 to 2010 and then tested on 2013 onward.
**Its one-year range held the real price 82% of the time across 3,407 forecasts it had never seen (goal 80%). The textbook formula
held it 75% of the time.** [How it was tested, the limits, and the code](research/README.md).

## How it tests itself

- **Accuracy score.** An 80% range should catch the real price 80% of the time. The app reports what it actually caught.
  A *range score* penalises lazy, wide ranges.
- **Nothing from the future.** Each forecast only sees data up to its date. Results released after the close count from the next
  day. Tests rewrite all later data and confirm the forecast doesn't change.
- **Fair benchmark.** Every comparison is against holding the index with dividends included.
- **Learning is judged on unseen data.** Corrections come from the older 60% of tests and are scored on the newer 40%. They're
  only used if the gain is bigger than luck would explain. The app reports it when it isn't.
- **The odds are tested too.** The chance of ending higher is scored against a simple guess: how often prices had risen up to
  that date. When it's no better than the guess, the app says so.
- **You can play against it.** Practise mode scores your ranges and the model's with the same rule, both blind to the future.
- **Honest error bars.** Stocks move together, so confidence intervals resample whole dates, not single forecasts.

## Known limits

- **Survivorship bias.** The list is today's 50 largest companies, which did well by definition.
- **Fundamentals aren't backtested.** Yahoo shows today's version of past figures. The SEC's free filings do hold the original
  ones for US companies, but this tool doesn't use them yet.
- **The scorecard isn't backtested**, for the same reason. It organises your thinking and doesn't predict prices.
- **Growth history is dated.** It covers 1950 to 2015 (The Base Rate Book, Credit Suisse, 2016), and buying other companies
  counts as growth.
- **Yahoo's data is unofficial** and sometimes missing or wrong. The Method page runs basic checks.
- **Update `stockapp/market.py` each January** with the new equity risk premium.

## Code map

```
app.py                    navigation, stock picker, page header
views/                    one file per page
loaders.py                cached downloads and the user's settings
ui.py                     shared look and info circles
stockapp/scorecard.py     the weighted scorecard
stockapp/model.py         CAPM + expected swings + simulated futures = the forecast
research/                 how the formulas were chosen and tested
stockapp/backtest.py      accuracy score, index comparison, portfolio test
stockapp/learn.py         learning from mistakes, weak spots
stockapp/baserates.py     how often companies of each size grew that fast
stockapp/practice.py      practise on the past: picks a date, hides the future, scores both sides
stockapp/report.py        the one-page thesis and its save file
stockapp/dcf.py           DCF, scenarios, reverse DCF, bank model
stockapp/fundamentals.py  three-statement checks and ratios
stockapp/peers.py         comparable companies
stockapp/risk.py          VaR, drawdown, Sharpe, alpha and beta
stockapp/market.py        equity risk premium table
stockapp/data.py          Yahoo and Bank of Canada, currency handling, data checks
stockapp/glossary.py      the text behind every info circle
stockapp/lessons.py       course and limits
```
