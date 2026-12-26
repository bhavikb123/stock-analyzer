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
| Summary | The main answers and key numbers on one screen, how earnings compare with estimates, and what analysts look at to make them |
| Scorecard | How well does this company fit **your** priorities? Split 100% between seven qualities, pick a style, rank all 50 companies |
| Financials | Is the company healthy? Four checks that matter to an owner (three for banks), three ratios to start with, volatility and how it makes beta, and data checks |
| Valuation | What is a share worth? Three methods (cash, peers and the stock's own past) blended with **your** weights, a reason for every starting number, and what today's price assumes |
| Dividends | What does it pay, can the company afford it, and has it grown faster than inflation? |
| Forecast | What range of prices is likely in a year, how often was that right, and what do analysts expect? Change the formula and test **yours** |
| Track record | Did past ranges hold? Did the stock beat the index, and how much of that was the stock itself? Could a rule have picked winners? |
| Learn | The glossary: every finance term in the app, in plain words |

Share a stock with a link: add `?ticker=AAPL` to the address.

## How the forecast works

This is the standard formula. Each part can be changed on the Forecast page.

1. **Direction: CAPM.** Expected return = 10-year bond yield + beta × equity risk premium. Beta is 2 years of weekly
   returns against the S&P 500 (or S&P/TSX for `.TO` tickers), adjusted toward 1. The premium is Aswath Damodaran's
   published estimate, using the figure known at the time of each forecast.
2. **Swings: a weighted mix.** 50% the stock's last 3 months, 20% its last year and 30% a typical large stock (32% a year).
   Recent swings say the most, and unusual ones tend to fade.
3. **Dividends come out.** CAPM gives a total return. A share price falls by each dividend, so the page takes the yield out before it shows
   a price. The tests below count dividends in both the ranges and the results.
4. **Futures: 5,000 simulations.** Daily moves are redrawn from the stock's own past, so extremes happen as often as they
   really did. Earnings days get larger moves, sized from past report days.

The weights were chosen on forecasts made from 1996 to 2010 and then tested on 2013 onward.
**Its one-year range held the real price 84% of the time across 3,407 forecasts it had never seen (goal 80%), so lately it has been a little
too wide. The textbook formula held it 80% of the time, with a range that was a tenth wider.** [How it was tested, the limits, and the code](research/README.md).

## How the scorecard works

1. **Each number scores 0 to 100** on a straight line between a weak and a strong value. Both ends can be changed on the page.
2. **Your weights always add up to 100%.** Moving one slider makes room in the ones you haven't set. No quality can count for more than
   30%, also when another one can't be measured.
3. **A weak spot can't be hidden.** A company with a quality in the bottom quarter of the scale (under 25) is never called a high match.
   Paying no dividend doesn't count as weak.
4. **An odd mix can't flatter a company.** It's only a high match if at least 3 of the 6 ready-made styles score it 65 or more. The rule is the same for
   a style button and for your own mix, and the balanced score always shows next to yours.

Checked on the app's 66 companies in December 2026: with no limits, some mix of weights could call every one of them a high match. With these
rules 12 can be, and none of those scores under 60 with balanced weights ([the script](research/scorecard_study.py)). Changing what counts as
good can't get around the rules either: weak spots and styles are always judged on the standard scale.

A stock's volatility is the same number on Summary, Financials, Scorecard and Forecast: daily moves over the last year. Beta uses another
window, 2 years of weekly moves, and the pages say so.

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
- **Honest error bars.** Stocks move together, so confidence intervals resample whole dates, not single forecasts.

## Known limits

- **Survivorship bias.** The list is today's 50 largest companies, which did well by definition.
- **Fundamentals aren't backtested.** Yahoo shows today's version of past figures. The SEC's free filings do hold the original
  ones for US companies, but this tool doesn't use them yet.
- **Banks and insurers are measured less fully.** Yahoo has no bad loans or official capital ratio (CET1), so their financial strength rests on
  one number: tangible common equity as a share of tangible assets.
- **The scorecard isn't backtested**, for the same reason. It organises your thinking and doesn't predict prices.
- **Growth history is dated.** It covers 1950 to 2015 (The Base Rate Book, Credit Suisse, 2016), and buying other companies
  counts as growth.
- **Yahoo's data is unofficial** and sometimes missing or wrong. *Is the data sound?* on the Financials page runs basic checks.
- **Update `stockapp/market.py`** each January with the new equity risk premium, and each March and September with the fund manager figures.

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
stockapp/dividends.py     dividend history, growth, inflation and whether it's affordable
stockapp/dcf.py           DCF, scenarios, reverse DCF, bank model
stockapp/fundamentals.py  health checks, ratios, how volatility makes beta, report-day moves
stockapp/peers.py         comparable companies
stockapp/risk.py          VaR, drawdown, Sharpe, alpha and beta
stockapp/market.py        yearly figures: equity risk premium, inflation, fund managers
stockapp/data.py          Yahoo, Bank of Canada and FRED (inflation), currency handling, data checks
stockapp/glossary.py      the text behind every info circle
```
