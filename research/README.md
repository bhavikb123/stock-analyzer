# Where the formulas come from

Three studies stand behind the app. The first two set its starting numbers, and the third checks whether a rule can beat the index.
All use free data, and you can rerun them.

## 1. The forecast

```bash
python research/forecast_study.py download   # price histories, once (several minutes)
python research/forecast_study.py race       # chooses the formula, 1996-2011 only
python research/forecast_study.py            # tests it on 2013 onward, writes results.json
```

**The formula**

- Direction: `10-year bond yield + beta × equity risk premium` (CAPM).
- Swings: `0.95 × recent^0.5 × year^0.2 × 32%^0.3`. *Recent* is the stock's volatility over the last 3 months, *year* is
  its last 12 months, and 32% is typical for a large US stock.
- Shape: 5,000 futures built from the stock's own past daily surprises, with bigger moves on earnings days.

**Why this one.** Every formula was chosen on forecasts made from 1996 to 2010, which had all played out by the end of 2011.
Only the winner was then tested on 2013 onward. Forecasts are for companies that were in the S&P 500 on that date, not today's winners.

| One-year range, 1996-2010 (3,957 forecasts) | Held the real price | Better than the textbook formula by |
|---|---|---|
| **The app's mix (50 / 20 / 30)** | 78.7% | **22.6%** |
| Equal parts | 79.2% | 22.5% |
| No typical stock (71 / 29 / 0) | 77.4% | 20.2% |
| Last 3 months only | 76.8% | 20.0% |
| Typical stock only | 79.2% | 18.8% |
| Last year only | 78.2% | 18.6% |

"Better" uses the Winkler interval score, which rewards ranges that are both narrow and right. The textbook formula takes the
average and volatility of the last 3 years and assumes a bell curve.

The first version 4 formula, GARCH(1,1), was in an earlier race on the same data (code in commit `6c6feaa`). The new mix scored 5.1%
better on the older years and tied it on the newer ones (0.3% worse). It replaced GARCH because it's as accurate and far easier to explain.

**The result on years it had never seen**

| Range | Forecasts | Held the real price (goal 80%) | 95% interval | Textbook | Better by |
|---|---|---|---|---|---|
| 1 month | 3,648 | 78.9% | 76.5 to 81.2% | 81.8% | 3.3% |
| 3 months | 3,604 | 82.3% | 80.3 to 84.1% | 82.8% | 6.3% |
| 6 months | 3,538 | 82.8% | 80.9 to 84.8% | 80.4% | 10.1% |
| **1 year** | 3,407 | **82.4%** | 80.7 to 84.0% | 74.8% | 18.9% |

The middle of the one-year range was typically 17% away from the real price. The range is useful. The middle is a rough guide.

**Limits.** Free price data leaves out some companies that went bust or were bought, so the real result would be a little worse.
One-year forecasts made a month apart overlap, so there's less independent evidence than the counts suggest.

## 2. The valuation

```bash
python research/valuation_study.py
```

It uses SEC filings from US companies with sales of at least $5 billion, starting in 2011 to 2020, each followed for five years.

| Guess for the next five years of sales growth | Miss, 2011-2015 starts | Miss, 2016-2020 starts |
|---|---|---|
| Next year's growth keeps going | 7.8 points | 10.7 points |
| Half next year's growth, half 4% | 5.2 | 6.3 |
| **A third next year's growth, two thirds 4%** | **5.0** | **5.4** |
| 4% for everyone | 6.3 | 5.7 |

The study uses what growth turned out to be next year, because free data has no old analyst forecasts. Real forecasts would miss by more.
The rule also holds for fast growers. Of the companies that had grown over 15% a year for three years and again the next year, no weight missed by less.
A 3-year average profit margin also predicted later margins slightly better than the latest year (7.0 against 7.2 points).

## 3. Beating the index

```bash
python research/index_study.py    # about a minute, after the download in part 1. Writes index_results.json
```

**The question.** Could a simple rule have picked stocks that beat the S&P 500? At the end of each month, the study ranks the companies that were
in the S&P 500 on that day, buys the best ones in equal amounts, and pays 0.1% on everything it buys and sells. It compares 28 versions: seven ideas,
the top 10% or 20%, held for 1 or 6 months. The one with the highest return on 1996-2011 is the rule. Nothing later is used to choose it.

**The rule it chose** is momentum: `price 1 month ago ÷ price 12 months ago - 1`. Hold the top 10% for one month.

| Return a year, dividends included | 1996-2011 (choosing) | 2013 to Nov 2026 (testing) | Volatility, testing | Biggest fall, testing |
|---|---|---|---|---|
| The rule, after costs | 12.8% | **13.4%** | 17.8% | -21.0% |
| S&P 500 | 6.3% | **14.5%** | 14.2% | -23.9% |
| Every company equally, no costs | 11.7% | 13.3% | 15.3% | -26.9% |

**The result: it didn't beat the index.** It won in 5 of 14 years. The 95% interval for the yearly gap is -4.7 to +3.3 points, and none of the
28 versions finished ahead of the S&P 500 after 2013. So the app forecasts a range and doesn't pick stocks.

**Limits**

- Free price data is missing many companies that failed or were bought. In 1996-2011 only about 180 to 340 of the 500 members have prices, which is
  why even "every company equally" looks far better than the index in those years. After 2013 it's about 445.
- Stocks with 100 or fewer different prices in a year are skipped as bad data. A few wrongly matched old tickers may remain.
- The rule was picked by its 1996-2011 return alone, but earlier experiments for this project had already looked at some results after 2013. So the test isn't
  perfectly blind. That would favour the rule, and it still lost.
- Falls are measured at month ends. Taxes aren't included.

**A check on better data.** Kenneth French's [data library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) includes companies
that failed. There, the tenth of US stocks with the strongest momentum beat the market by 8.8 points a year in 1964-1995, 4.0 in 1996-2009 and 2.7 in
2010-2026, before costs. The last two can't be told apart from luck (t-stats of 1.3 and 1.1). His data isn't copied here.
