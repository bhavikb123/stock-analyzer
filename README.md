# Stock Analyzer

Value a company, see the likely range of its future price, and check how often those ranges were right.
Every weight in the analysis can be changed to match what matters to you, and every term has an ⓘ that explains it.

Free data only: Yahoo Finance (through `yfinance`), the Bank of Canada, FRED and Ken French's data library. No API keys.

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

## Updating the public site

The public site runs the `live` branch. Build each new version on its own branch, then merge it into `live`: the site updates itself and the address stays the same.

Streamlit puts a free app to sleep after 12 hours without visitors. A job on the `main` branch (`.github/workflows/keep-awake.yml`) opens the
site every 3 hours to prevent that. GitHub pauses it after 60 days without a change to the repository: restart it under Actions > Keep app awake.

## Put it online with Google Cloud Run

Open [Google Cloud Shell](https://shell.cloud.google.com), then paste:

```bash
cd ~; git clone -b live https://github.com/bhavikb123/stock-analyzer; cd stock-analyzer && git pull && bash deploy/google-cloud.sh
```

It needs a Google Cloud billing account. Run it again to publish an update. The free monthly allowance covers about 50 hours of the app being open.
Past that it costs about US$0.10 an hour, so set a spending limit for Cloud Run.

## Pages

| Page | What it answers |
|---|---|
| Summary | The main answers and key numbers on one screen, how earnings compare with estimates, how an estimate is made, and what analysts expect |
| Scorecard | How well does this company fit **your** priorities? Split 100% between seven qualities, or start from one of seven investing styles, and rank all 50 companies |
| Financials | Is the company healthy? Four checks that matter to an owner (three for banks), the 10 main ratios next to what's typical for its sector (8 for banks), and what beta is and why it matters |
| Valuation | What is a share worth? Three methods (cash, peers and the stock's own past) blended with weights you can change, a reason for every starting number, and what today's price assumes |
| Dividends | What does it pay, can the company afford it, and has it grown faster than inflation? |
| Forecast | What range of prices is likely in a year, and how often was that right? What do analysts expect, and which of them count the most? Change the formula and test it |
| Track record | Did past ranges hold? Were the misses caused by the stock itself, its industry or the whole market? Did a stock-picking rule beat the index? |
| Learn | The glossary: every finance term in the app, in plain words |

Share a stock with a link: add `?ticker=AAPL` to the address.

## How the forecast works

This is the default formula. Each part can be changed on the Forecast page.

1. **Direction, 80%: CAPM with size, value and momentum.** CAPM is the 10-year bond yield + beta × the equity risk premium. It misses three patterns:
   small companies, cheap companies and recent winners have earned extra. So we add half of what each has paid since 1963, times how much the stock moves with that group.
   For Canadian listings the moves come from data for the US and Canada together.
2. **Direction, 20%: analysts' price targets.** Newer targets count for more, and so do firms with a longer and better record.
3. **Swings: a weighted mix.** 50% the stock's last 3 months, 20% its last year and 30% a typical large stock (32% a year).
   Recent swings say the most, and unusual ones tend to fade.
4. **Dividends come out.** A share price falls by each dividend, so the page takes the yield out before it shows a price.
   The tests below count dividends in both the ranges and the results.
5. **Futures: 5,000 simulations.** Daily moves are redrawn from the stock's own past, so extremes happen as often as they
   really did. Earnings days get larger moves, sized from past report days.

The weights for swings were chosen on forecasts made from 1996 to 2010, and the formula was then tested on 2013 onward.
**Its one-year range held the real price 84% of the time across 3,407 forecasts (goal 80%), so lately it has been a little too wide.
The textbook formula held it 80% of the time, with a range that was a tenth wider.** Size, value, momentum and analysts are there because the reasons
are well documented. They hardly changed the result: with CAPM alone it was also 84%. [How it was tested, the limits, and the code](research/README.md).

## How the scorecard works

1. **Each number is compared with 487 real S&P 500 companies.** The middle one scores 50, one that beats 9 in 10 scores 100, and one that loses to 9 in 10
   scores 0. Value, growth, profitability and financial strength are compared inside the company's own sector. You can change these numbers on the page.
2. **Your weights always add up to 100%.** There's no limit on a single quality. Moving one slider makes room in the ones you haven't set.
3. **The seven styles start from evidence.** Balanced gives the most to profitability (25%) and momentum (20%), because they did best for their risk
   since 1963. The other styles follow what big index makers look at, and their exact percentages are our judgement.
4. **A weak spot can't be hidden.** A company with a quality under 15 is never called a high match. Paying no dividend doesn't count as weak.
5. **An odd mix can't flatter a company.** It's only a high match if it scores 60 or more and at least 4 of the 7 styles agree.

Checked on the 487 companies: 17% are a high match with Balanced weights. Put all the weight on each company's best quality and 96% score 60 or more,
but still only 17% are called a high match ([the script](research/scale_study.py)). Weak spots and styles always use the default numbers, so changing what counts as good can't get around the rules.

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
  one number: tangible common equity as a share of tangible assets. Canadian ones get no score for it, because their accounts count capital differently.
- **The scorecard isn't backtested**, for the same reason. Only the Balanced weights lean on past returns. It organises your thinking and doesn't predict prices.
- **Growth history is dated.** It covers 1950 to 2015 (The Base Rate Book, Credit Suisse, 2016), and buying other companies
  counts as growth.
- **Yahoo's data is unofficial** and sometimes missing or wrong. *Is the data sound?* on the Financials page runs basic checks.
- **Update `stockapp/market.py`** each January with the new equity risk premium, and each March and September with the fund manager figures.
- **Rerun once a year:** `research/scale_study.py` (good numbers) and `research/analyst_study.py` (analysts' records). They're from December 2026.

## Code map

```
app.py                    navigation, stock picker, page header
views/                    one file per page
loaders.py                cached downloads and the user's settings
ui.py                     shared look and info circles
stockapp/scorecard.py     the weighted scorecard (good_numbers.json: what S&P 500 companies look like)
stockapp/model.py         expected return + expected swings + simulated futures = the forecast
stockapp/factors.py       size, value and momentum, from Ken French's data
stockapp/analysts.py      which analysts' targets count the most
research/                 how the formulas were chosen and tested
stockapp/backtest.py      accuracy score, index comparison, portfolio test
stockapp/learn.py         learning from mistakes, weak spots
stockapp/baserates.py     how often companies of each size grew that fast
stockapp/dividends.py     dividend history, growth, inflation and whether it's affordable
stockapp/dcf.py           DCF, scenarios, reverse DCF, bank model
stockapp/fundamentals.py  health checks, the main ratios, beta, report-day moves
stockapp/peers.py         comparable companies (peers.json: who they are, why, and the source)
stockapp/risk.py          VaR, drawdown, Sharpe, alpha and beta, and what caused each miss
stockapp/market.py        yearly figures: equity risk premium, inflation, fund managers
stockapp/data.py          Yahoo, Bank of Canada and FRED (inflation), currency handling, data checks
stockapp/backup.py        company facts from the accounts, for when Yahoo refuses its summary (profiles.json: what each company does)
stockapp/glossary.py      the text behind every info circle
```
