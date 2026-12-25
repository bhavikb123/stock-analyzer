# Where the formulas come from

Three studies stand behind the app. The first two set its starting numbers, and the third checks whether a rule can beat the index.
All use free data, and you can rerun them.

## 1. The forecast

```bash
python research/forecast_study.py download   # price histories, once (several minutes)
python research/forecast_study.py race       # compares versions of the formula, 1996-2011 only
python research/forecast_study.py            # tests the app's formula on 2013 onward, writes results.json
```

**The formula**

- Direction: `10-year bond yield + beta × equity risk premium` (CAPM).
- Swings: `recent^0.5 × year^0.2 × 32%^0.3`, a weighted geometric average. *Recent* is the stock's volatility over the last 3 months,
  *year* is its last 12 months, and 32% is typical for a large US stock in 1996 to 2011.
- Shape: 5,000 futures built from the stock's own past daily surprises, with bigger moves on earnings days.

**Why this one.** Every choice was made on forecasts from 1996 to 2010, which had all played out by the end of 2011.
Only then was the formula tested on 2013 onward. Forecasts are for companies that were in the S&P 500 on that date, not today's winners.
Scores use the Winkler interval score, which rewards ranges that are both narrow and right.

| Expected volatility, one year ahead, 1996-2010 (3,957 forecasts) | Held the real price (goal 80%) | Score against the app's (95% interval) |
|---|---|---|
| **The app's mix (50 / 20 / 30)** | 81.0% | |
| The same, made 5% narrower | 78.7% | 0.1% better (-0.3 to 0.6) |
| The same, as a plain average | 81.9% | 1.0% worse (-1.4 to -0.6) |
| Equal parts | 81.2% | 0.2% worse (-0.5 to 0.2) |
| No typical stock (71 / 29 / 0) | 79.2% | 3.3% worse |
| Last 3 months only | 78.7% | 3.6% worse |
| Typical stock only | 80.9% | 4.8% worse |
| Last year only | 80.1% | 5.7% worse |

- **Mixing matters. The exact weights don't.** Equal parts did as well, within luck.
- **No trim.** Up to December 2026 the app made every range 5% narrower. These older years don't support that: the gain is within luck,
  and without it the 80% range is closer to 80%. So it was removed.
- **Geometric, not plain.** A plain average is easier to check by hand but did slightly worse. The app shows the sum either way.

| Expected return, same forecasts | Score against CAPM (95% interval) | Middle typically missed by |
|---|---|---|
| **CAPM** | | 21.5% |
| The same return for every stock (beta of 1) | the same (-0.2 to 0.1) | 21.3% |
| Bond yield only | 1.0% worse (-2.1 to 0.1) | 22.5% |
| The stock's own last 3 years continue | 17.2% worse (-20.9 to -13.9) | 23.4% |

So the honest case for CAPM is that it's far better than assuming the past repeats. It wasn't better than giving every stock the same return.
We keep it because it's the standard way to price risk and it costs nothing.

The first version 4 formula, GARCH(1,1), was in an earlier race on the same data (code in commit `6c6feaa`). The mix scored about 5%
better on the older years and tied it on the newer ones. It replaced GARCH because it's as accurate and far easier to explain.

**The result on years it had never seen**

| Range | Forecasts | Held the real price (goal 80%) | 95% interval | Textbook | Better by | Typical width, ours / textbook |
|---|---|---|---|---|---|---|
| 1 month | 3,648 | 81.3% | 79.0 to 83.4% | 82.9% | 2.4% | 20 / 20 points |
| 3 months | 3,604 | 84.0% | 82.1 to 85.8% | 84.4% | 3.8% | 34 / 36 points |
| 6 months | 3,538 | 84.4% | 82.6 to 86.2% | 83.7% | 5.9% | 50 / 53 points |
| **1 year** | 3,407 | **84.3%** | 82.7 to 85.8% | 79.8% | 10.3% | 72 / 80 points |

The one-year range has been a little too wide lately: 84.3% against a goal of 80%. It stays as it is, because narrowing it now would be
tuning on the test years.

**The textbook formula** takes the average and volatility of past returns and assumes a bell curve. We give it 3 years, which is the history
our formula gets and was also its best window on the older years. Up to December 2026 this page used 2 years by mistake while saying 3,
which made our lead look bigger (18.9%) than it was.

| Textbook window, one year ahead | Held, 1996-2010 | We score better by | Held, 2013 onward | We score better by |
|---|---|---|---|---|
| 1 year | 69.7% | 28% | 67.7% | 30% |
| 2 years | 74.8% | 22% | 74.8% | 18% |
| 3 years | 77.2% | 19% | 79.8% | 10% |

**Why 80%.** A range that never missed would have to run from zero to almost any price. The app shows 80% as the middle ground between
a 50% range (a coin flip) and a 95% range (rarely wrong, but very wide). On the newer years each was right at least as often as it promised.
The older years are in brackets, and there the one-year 95% range was slightly overconfident.

| Range | Goal 50% | Goal 80% | Goal 95% |
|---|---|---|---|
| 1 month | 51.7% (53.2%) | 81.3% (83.0%) | 95.1% (95.4%) |
| 3 months | 53.1% (53.4%) | 84.0% (83.0%) | 96.2% (94.6%) |
| 6 months | 55.7% (53.3%) | 84.4% (82.4%) | 96.0% (94.7%) |
| 1 year | 52.1% (50.3%) | 84.3% (81.0%) | 95.8% (93.7%) |

**Risky stocks.** The one-year forecasts were split into three equal groups by the volatility the formula expected. The last row is part of the wild group.

| Group | Expected volatility | Held the real price (goal 80%) | Ended below / above | Older years | Typical width |
|---|---|---|---|---|---|
| Calm | under 24.0% | 84.4% | 7% / 9% | 82.3% | 57 points |
| Normal | 24.0 to 29.7% | 84.3% | 7% / 9% | 77.8% | 72 points |
| Wild | over 29.7% | 84.2% | 6% / 10% | 82.8% | 94 points |
| The wildest | over 45% (169 forecasts) | 82.2% | 1% / 17% | 84.2% | 136 points |

The cut points are for 2013 onward. The older years are split into thirds at their own cut points. For the wildest stocks the range is so wide
that it says little, only 34% landed in the middle half, and almost every miss was a price that rose above the range.

**What drives the range.** `stockapp/risk.py` splits a stock's variance into the market (beta² × the market's variance), its sector (a sector fund,
after taking out the market) and the company itself, using 2 years of 5-day moves. The parts add up to 100%. A large stock is part of its own index and
sector fund, so it's taken out of both first (`stockapp/fund_weights.json`). Shopify is 26% of its sector fund: with it left in, the sector seemed to explain
45% of its swings, and without it 21%. A sector that moved the opposite way gets 0%. The split explains the range after the fact and doesn't change it. Each past miss is split the same way into the market, earnings days and the rest.

The middle of the one-year range was typically 17% away from the real price. The range is useful. The middle is a rough guide.

**Limits.** Only companies in the S&P 500 were tested, so the results may not carry over to the Canadian stocks in the app.
Free price data leaves out some companies that went bust or were bought, so the real result would be a little worse.
One-year forecasts made a month apart overlap, so there's less independent evidence than the counts suggest.

## 2. The valuation

```bash
python research/valuation_study.py          # growth and margins
python research/weights_study.py            # weights and the return on new money (run forecast_study.py first)
python research/weights_study.py --today    # the app's DCF against today's price for the 50 big companies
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

Growth above 40% counts as 40%. After a year like that (190 cases, 145 companies) the middle company grew 15% a year over five years. The rule missed by 9.1 points with the cap at 40%, 10.0 at 60% and
13.0 without one. Averaging this year's and next year's growth didn't help either (5.3 against 5.1 points).

| Guess for the profit margin five years later | Miss, all 3,301 cases | Miss, when a year was under half the latest margin (421) |
|---|---|---|
| Latest year | 7.2 points | 8.3 |
| Average of 3 years | 7.0 | 9.8 |
| **Average of 3 years, without those under half the latest** | **6.8** | **8.2** |

The third rule matters for companies that have only just become profitable, such as Shopify.

### How much each method counts

There's no official formula. We read what professionals do, then tested mixes ourselves.

| Source | What it says |
|---|---|
| [Pinto, Robinson and Stowe, 2019](https://econpapers.repec.org/RePEc:wly:revfec:v:37:y:2019:i:2:p:219-233), 1,980 CFA Institute members | 92.8% use market multiples and 78.8% use present value methods like a DCF. The journal page shows only the abstract. We read the numbers in Exhibit 3 of the [2015 draft](https://forum.valuepickr.com/uploads/short-url/9U6YjRODsuuOpEsJtnT1cEmUwsl.pdf), kept on an investing forum. The survey asks who uses each method, not how much weight they give it |
| [Asquith, Mikhail and Au](https://www.nber.org/papers/w9246.pdf), US analyst reports | 99.1% mention an earnings multiple and 12.8% a DCF. About 54% of targets were reached. The method made no difference |
| [Liu, Nissim and Thomas](https://business.columbia.edu/sites/default/files-efs/pubfiles/318/Equity_Valuation_Using_Multiples.pdf) | Multiples of forecast profit explain prices best, and peers from the same industry help |
| [Kaplan and Ruback](https://nber.org/papers/w4724) | In 51 large buyouts, a DCF was at least as accurate as comparing companies |
| [Brownen-Trinh and others, 2023](https://www.bayes.city.ac.uk/__data/assets/pdf_file/0010/729694/Brownen-Trinh-et-al-2023-How-equity-research-analysts-value-banks.pdf), bank analysts | Where the whole bank was valued at once (1,764 reports), multiples were used 1,704 times, residual income 80 times and dividend models 94 times. A report can use more than one |
| [McKinsey](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/the-right-role-for-multiples-in-valuation) | Pick peers with similar growth and return on capital, even if few, and use forward multiples. It prefers a DCF as the main method |
| [OTP Bank's method](https://www.otpbank.hu/static/elemzesikozpont/other/elemzesek/12826_equityvaluationmethodology.pdf) | A target can be a weighted average, and the reason for the weights must be explained |
| [Henry Fund, University of Iowa, on Apple, Nov 2025](https://henryfund.tippie.uiowa.edu/sites/henryfund.tippie.uiowa.edu/files/2025-11/f25_AAPL.pdf) | 50% DCF, 30% dividends, 20% peers. Its DCF gave $206 when the price was about $270 |

Our test valued 562 US companies (3,461 company-years, priced in March 2011 to 2025) with the app's DCF and with the P/E of the three most alike companies in their industry.
The table shows the middle gap to the share price. Lower is closer.

| Weight on the DCF | 0% | 10% | 20% | 30% | 40% | 50% | 60% | 80% | 100% |
|---|---|---|---|---|---|---|---|---|---|
| Growing under 10% a year (2,367) | .320 | .303 | **.295** | .296 | .297 | .301 | .307 | .316 | .350 |
| - no close peer (754) | .339 | .317 | .308 | **.298** | .303 | .308 | .323 | .330 | .364 |
| - one or two close peers (1,236) | .324 | .307 | .302 | .299 | .296 | .293 | **.290** | .302 | .334 |
| - three close peers (377) | .262 | **.260** | .261 | .278 | .292 | .300 | .314 | .340 | .380 |
| Growing over 10% a year (1,094) | **.384** | .386 | .392 | .393 | .405 | .414 | .419 | .447 | .515 |
| - no close peer (523) | **.390** | .401 | .429 | .435 | .458 | .470 | .474 | .519 | .586 |
| - one or two close peers (478) | .418 | .395 | .388 | **.375** | .379 | .390 | .390 | .405 | .458 |
| - three close peers (93) | .271 | .274 | .273 | **.246** | .254 | .264 | .306 | .345 | .417 |
| A loss in the last 4 years (319) | .469 | .484 | .500 | .489 | .475 | **.465** | .474 | .512 | .558 |

Bold marks the smallest gap in each row, not our choice. **The starting weights are judgements inside the range the test allows:**

- **Companies growing under 10% a year start at 40% DCF.** Anything from 10% to 50% was within one point of the best. The best was 20% in 2011-2018 and 30% in 2019-2025.
- **Faster growers start at 20%.** Up to 30% was within one point of the best, and more was worse. A little DCF is kept because it's the only method here that looks at the business itself.
- **Peers that don't match well don't change the weights.** They make every mix less certain, so the page adds a warning. An earlier draft moved to 50/50 when no peer was close. That was wrong for fast growers:
  there the DCF made it worse (.429 at 20%, .470 at 50%), and the table that mixed fast and slow companies hid it.
- **How far to trust one value.** With these weights, 92% of the past values were less than 2.5 times away from the price and about 3 in 4 less than 1.75 times. Beyond the first the app says there's no reliable value,
  and beyond the second that it's shaky. It also says shaky when the two methods are over 2 times apart (26% of cases), because those missed by .414 against .295 for the rest.
- **A high margin alone doesn't change the weights.** For slow growers with margins over 20%, anything up to 40% was within about one point (.243 to .255).
- **After a recent loss, every mix missed by about half again as much.** So the app keeps the weights and says plainly that the value isn't reliable.

For banks (15 of them, 164 bank-years) nearly every mix did about equally well, so 30% is a judgement that leans on what bank analysts do.
Analyst targets start at 0%, because they're opinions built from the same methods and would count them twice.

**Close to the price isn't the same as right.** No mix could tell which stocks would beat the index over the next 1, 3 or 5 years (rank correlations between -0.03 and 0.04).

### What changed in the DCF for version 5

| Change | Why | Middle value ÷ price, 45 non-banks |
|---|---|---|
| Version 4 | | 0.56 |
| Return on new money after year 10 starts at 15%, or 20% with margins above 20% (before: 3 points above the discount rate, at least 10%) | Six to ten years on, big companies earned 13% to 23%, and 19% to 36% with high margins. The ranges depend on how missing takeover figures are treated. We start near the low end, because failed companies are missing | 0.61 |
| Time since the last annual report now counts | A report can be a year old, and the old version discounted as if it came out today | 0.58 |
| Both | | 0.64 |
| It starts from this year's expected sales. Before, next year's growth was applied to the last annual report, so this year's own growth was never counted | Analysts expected NVIDIA's sales to grow 96% this year and 72% next year. Only the 72% was used, and a year too early | |
| Growth over 40% counts as 40% (before: 60%), and margins under half the latest are left out | See the tables above | |
| Long-term investments are counted, such as Apple's $80 billion of bonds and Coca-Cola's $20 billion of stakes in its bottlers | Operating profit leaves out what they earn, so they were counted nowhere. Left out for health insurers and GE, which hold them to pay insurance claims | |
| All of them | | **0.76** |

The discount rate still follows today's bond yield and market premium. Apple's DCF moved from about $146 to $176 with a price of $346, so it's still far below. NVIDIA's went above its price, and 11 of the 45 are now above.
A gap below is normal: over the same test, the DCF of the typical US company worth over $100 billion went from 1.64 times the price in March 2012 to 0.66 times in March 2025, while 10-year rates went from about 2% to 4% and prices climbed.
Buybacks aren't added, because they split the same value over fewer shares after spending the cash.

### Peers

For each company we list its direct rivals and rank them by the gap in size, revenue growth and operating margin. Share prices and P/E ratios play no part. The closest two or three are used,
but a more direct rival goes before a slightly closer match:

- **Apple:** Google (phones), Microsoft (computers) and Meta. Amazon is closer in size and growth, but it's mostly a shop that keeps 13% of sales, against 38% for Meta and 33% for Apple.
- **Microsoft and Amazon:** each other and Google, the three big cloud companies, then Apple for Microsoft and Walmart for Amazon.
- **Meta:** Google and Amazon, the other two big sellers of online ads, then Microsoft.
- **Tesla:** GM, Toyota and BYD, the biggest maker of electric cars. All are over 5 times smaller, so nothing matches.
- **Coca-Cola:** Pepsi, Monster and Keurig Dr Pepper, the other big US drinks companies. Keurig Dr Pepper has just bought a coffee company, so its 71% growth doesn't get a tick, but its forward P/E already counts the bigger company on both sides.
- NVIDIA and Intel for AMD, AMD for Broadcom, and BJ's for Costco.

A tick on the page needs the same industry on Yahoo Finance (or a place on our short list of direct rivals from other industries, `RIVALS` in `stockapp/tickers.py`), a size between half and twice,
growth within 5 points, or margin within 5 points (return on equity for banks). Three ticks make a close match, unless one company is more than 5 times the size of the other.
On Dec 24, 2026, 19 of the 55 companies had no close match, among them Microsoft, NVIDIA, Amazon and Tesla.

Every forward P/E covers the next 12 months. Yahoo's own is for the next financial year, which ends in September 2028 for Apple and in December 2027 for Google, so comparing those would mix periods.
For companies that report in another currency than they trade in, Yahoo mixes the two, so there we keep its own number.

McKinsey's advice is about return on capital. That needs every rival's full accounts, so margin stands in for it.

### Limits

- Most companies that failed or were bought are missing, which flatters the results.
- Past sales growth stands in for the analyst forecasts the app uses, and trailing P/E for forward P/E. The past DCFs leave out long-term investments.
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
