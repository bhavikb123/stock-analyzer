# Where the formulas come from

Three studies stand behind the app. The first two set its starting numbers, and the third checks whether a rule can beat the index.
All use free data, and you can rerun them.

## 1. The forecast

```bash
python research/forecast_study.py download   # price histories, once (several minutes)
python research/forecast_study.py race       # chooses the formula, 1996-2011 only
python research/forecast_study.py levels     # checks the 50, 80 and 95% ranges, 1996-2011 only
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

**Why 80%.** A range that never missed would have to run from zero to almost any price. The app shows 80% as the middle ground between
a 50% range (a coin flip) and a 95% range (rarely wrong, but very wide). Each level was right about as often as it promised:

| Range | Goal 50% | Goal 80% | Goal 95% |
|---|---|---|---|
| 1 month | 49.9% | 78.9% | 94.2% |
| 3 months | 51.4% | 82.3% | 95.3% |
| 6 months | 53.8% | 82.8% | 95.3% |
| **1 year** | **49.9%** | **82.4%** | **95.1%** |
| 1 year, older years 1996-2010 | 48.4% | 78.7% | 92.7% |

**Risky stocks.** The one-year forecasts were split into three equal groups by the volatility the formula expected.

| Group | Expected volatility | Held the real price (goal 80%) | Older years | Typical width |
|---|---|---|---|---|
| Calm | under 22.8% | 82.7% | 79.7% | 54.5 points |
| Normal | 22.8 to 28.2% | 82.6% | 75.1% | 68.5 points |
| Wild | over 28.2% | 81.8% | 81.3% | 89.4 points |

The cut points are for 2013 onward. The older years are split into thirds at their own cut points.
Nothing here gave a reason to change the formula, so it stayed the same.

**What drives the range.** `stockapp/risk.py` splits a stock's variance into the market (beta² × the market's variance), its sector (a sector fund,
after taking out the market) and the company itself, using 2 years of 5-day moves. The parts add up to 100%. It explains the range after the fact
and doesn't change it. Each past miss is split the same way into the market, earnings days and the rest.

The middle of the one-year range was typically 17% away from the real price. The range is useful. The middle is a rough guide.

**Limits.** Free price data leaves out some companies that went bust or were bought, so the real result would be a little worse.
One-year forecasts made a month apart overlap, so there's less independent evidence than the counts suggest.

## 2. The valuation

```bash
python research/valuation_study.py          # growth and margins
python research/weights_study.py            # weights and the return on new money (run forecast_study.py first)
python research/weights_study.py --peers    # how today's peers were picked
```

### Growth and margins

This uses SEC filings from US companies with sales of at least $5 billion, starting in 2011 to 2020, each followed for five years.

| Guess for the next five years of sales growth | Miss, 2011-2015 starts | Miss, 2016-2020 starts |
|---|---|---|
| Next year's growth keeps going | 7.8 points | 10.7 points |
| Half next year's growth, half 4% | 5.2 | 6.3 |
| **A third next year's growth, two thirds 4%** | **5.0** | **5.4** |
| 4% for everyone | 6.3 | 5.7 |

The study uses what growth turned out to be next year, because free data has no old analyst forecasts. Real forecasts would miss by more.
The rule also holds for fast growers. Of the companies that had grown over 15% a year for three years and again the next year, no weight missed by less.
A 3-year average profit margin also predicted later margins slightly better than the latest year (7.0 against 7.2 points).

### How much each method counts

There's no official formula. We read what professionals do, then tested mixes ourselves.

| Source | What it says |
|---|---|
| [Pinto, Robinson and Stowe, 2019](https://econpapers.repec.org/RePEc:wly:revfec:v:37:y:2019:i:2:p:219-233), 1,980 CFA Institute members | 92.8% use market multiples and 78.8% use present value methods like a DCF |
| [Asquith, Mikhail and Au](https://www.nber.org/papers/w9246.pdf), US analyst reports | 99.1% mention an earnings multiple and 12.8% a DCF. About 54% of targets were reached. The method made no difference |
| [Liu, Nissim and Thomas](https://business.columbia.edu/sites/default/files-efs/pubfiles/318/Equity_Valuation_Using_Multiples.pdf) | Multiples of forecast profit explain prices best, and peers from the same industry help |
| [Kaplan and Ruback](https://nber.org/papers/w4724) | In 51 large buyouts, a DCF was at least as accurate as comparing companies |
| [Brownen-Trinh and others, 2023](https://www.bayes.city.ac.uk/__data/assets/pdf_file/0010/729694/Brownen-Trinh-et-al-2023-How-equity-research-analysts-value-banks.pdf), bank analysts | 1,704 reports relied on multiples alone, against 80 on residual income and 94 on dividends |
| [McKinsey](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/the-right-role-for-multiples-in-valuation) | Pick peers with similar growth and return on capital, even if few, and use forward multiples. It prefers a DCF as the main method |
| [OTP Bank's method](https://www.otpbank.hu/static/elemzesikozpont/other/elemzesek/12826_equityvaluationmethodology.pdf) | A target can be a weighted average, and the reason for the weights must be explained |
| [Henry Fund, University of Iowa, on Apple, Nov 2025](https://henryfund.tippie.uiowa.edu/sites/henryfund.tippie.uiowa.edu/files/2025-11/f25_AAPL.pdf) | 50% DCF, 30% dividends, 20% peers. Its DCF gave $206 when the price was about $270 |

Our test valued 542 US companies (3,360 company-years, priced in March 2011 to 2025) with the app's DCF and with the P/E of the three most alike companies in their industry.
The table shows the middle gap to the share price. Lower is closer.

| Weight on the DCF | 0% | 10% | 20% | 30% | 40% | 50% | 60% | 80% | 100% |
|---|---|---|---|---|---|---|---|---|---|
| Steady companies | .338 | .317 | .310 | .309 | **.304** | .310 | .314 | .323 | .362 |
| Growing over 10% a year, or margin over 20% | .347 | .345 | **.343** | .341 | .349 | .350 | .348 | .373 | .424 |

So steady companies start at 40% DCF and the others at 20%. The differences between nearby mixes are small. For the second group the best mix was 30% to 50% in the older half and 10% in the newer half.
For banks (15 of them, 164 bank-years) nearly every mix did about equally well, so 30% is a judgement that leans on what bank analysts do.
Analyst targets start at 0%, because they're opinions built from the same methods and would count them twice.

**Close to the price isn't the same as right.** No mix could tell which stocks would beat the index over the next 1, 3 or 5 years (rank correlations between -0.03 and 0.04).

### What changed in the DCF for version 5

| Change | Why | Middle value ÷ price, 45 non-banks |
|---|---|---|
| Before | | 0.56 |
| Return on new money after year 10 starts at 15%, or 20% with margins above 20% (before: 3 points above the discount rate, at least 10%) | Six to ten years on, big companies earned 13% to 23%, and 19% to 36% with high margins. The ranges depend on how missing takeover figures are treated. We start near the low end, because failed companies are missing | 0.61 |
| Time since the last annual report now counts | A report can be a year old, and the old version discounted as if it came out today | 0.58 |
| Both | | **0.64** |

We checked growth and margins against the filings too, and found no reason to raise them. The discount rate still follows today's bond yield and market premium. Apple's DCF moved from about $146 to $160 with a price of $346, so it's still far below.
That gap is normal: over the same test, the DCF of the typical US company worth over $100 billion went from 1.56 times the price in March 2012 to 0.65 times in March 2025, while 10-year rates went from about 2% to 4% and prices climbed.
Buybacks aren't added, because they split the same value over fewer shares after spending the cash.

### Peers

For each company we list its direct rivals and rank them by the gap in size, revenue growth and operating margin. Share prices play no part.
The closest two or three are used. A third is left out if it isn't a real rival or has little in common.
In a few cases a slightly less similar company is a more direct rival and was used instead: Meta over Amazon for Apple (a near tie, and Meta's margin is closer), NVIDIA and Intel for AMD, AMD for Broadcom,
and BJ's for Costco.

### Limits

- Most companies that failed or were bought are missing, which flatters the results.
- Past sales growth stands in for the analyst forecasts the app uses, and trailing P/E for forward P/E.
- Filings can include later corrections, and only 11 to 48 companies a year were worth over $100 billion.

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
