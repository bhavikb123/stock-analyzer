# Where the formulas come from

These studies set the app's default numbers and check them. All use free data, and you can rerun them. Only totals are saved here, never the
downloaded prices, targets or filings.

| Part | Scripts |
|---|---|
| 1. The forecast | `forecast_study.py`, `factor_study.py`, `analyst_study.py` |
| 2. The valuation | `weights_study.py`, `growth_study.py`, `valuation_study.py`, `multiples_study.py` |
| 3. The scorecard | `scale_study.py` |
| 4. Beating the index | `index_study.py` |

## 1. The forecast

```bash
python research/forecast_study.py download   # price histories, once (several minutes)
python research/analyst_study.py download    # past analyst targets, once (about 15 minutes)
python research/factor_study.py download     # Ken French's factors, once
python research/analyst_study.py             # how right analysts were, writes analyst_results.json
python research/factor_study.py              # size, value and momentum, writes factor_results.json
python research/forecast_study.py race       # compares versions of the formula, 1996-2011 only
python research/forecast_study.py            # tests the default formula on 2013 onward, writes results.json
```

**The default formula**

- Direction, 80%: `10-year bond yield + beta × equity risk premium + half × (size + value + momentum)`. Each of the three is what that group has paid
  since 1963, times how much the stock moves with it (2 years of 5-day returns, pulled a third of the way to 0). This is a simpler version of the Carhart four-factor model: beta is measured on its own, as in CAPM, and the premiums count at half.
- Direction, 20%: analysts' 12-month price targets, plus the dividend yield, because targets leave dividends out.
- Swings: `recent^0.5 × year^0.2 × 32%^0.3`, a weighted geometric average. *Recent* is the stock's volatility over the last 3 months,
  *year* is its last 12 months, and 32% is typical for a large US stock in 1996 to 2011.
- Shape: 5,000 futures built from the stock's own past daily surprises, with bigger moves on earnings days (tested separately, below).

Canadian listings use French's North American factors (US and Canada, from 1990) after his US ones. That was only tested on US companies.

**The result.** Forecasts are for companies that were in the S&P 500 on that date, not today's winners. Ranges and results are total returns, with dividends
counted in both.

| Range | Forecasts from 2013 on | Held the real price (goal 80%) | 95% interval | Textbook | Better by | Typical width, ours / textbook |
|---|---|---|---|---|---|---|
| 1 month | 3,648 | 81.4% | 79.2 to 83.6% | 82.9% | 2.4% | 20 / 20 points |
| 3 months | 3,604 | 84.2% | 82.2 to 86.0% | 84.4% | 4.0% | 35 / 36 points |
| 6 months | 3,538 | 84.7% | 82.9 to 86.5% | 83.7% | 6.0% | 50 / 53 points |
| **1 year** | 3,407 | **84.5%** | 82.9 to 86.0% | 79.8% | 10.3% | 73 / 80 points |

*Better by* uses the Winkler interval score, which rewards ranges that are both narrow and right. The one-year range has been a little too wide lately.
It stays as it is, because narrowing it now would be tuning on the test years.

**The textbook formula** takes the average and volatility of the past 3 years and assumes a bell curve. Three years was its best window, on the older years and on the newer ones.

### Do size, value, momentum and analysts help?

**Hardly. They tie with CAPM alone.** We include them because the reasons are well documented, not because they make the forecast sharper.

| One year ahead | Default formula | CAPM alone |
|---|---|---|
| Held the real price, 2013 on | 84.5% | 84.3% |
| Middle typically missed by | 17.3% | 17.3% |
| Range score, 2013 on | | the same (95% interval -0.3% to 0.5%) |
| Range score, 1996-2010, without analysts | | 0.5% better (0.3 to 0.7) |

**Size, value and momentum.** Every S&P 500 member got an expected return each month, using only what was known then.

| | Average miss, 1999-2011 (43,530 forecasts) | 2013-2025 (66,943) | Rank correlation with what happened |
|---|---|---|---|
| CAPM | 26.66% | 21.97% | .003 and -.009 |
| **+ half of all three (the app)** | 26.62% | 21.94% | .010 and .010 |
| + all of all three | 26.64% | 21.94% | .009 and .019 |
| + momentum only | 26.67% | 21.94% | .013 and .026 |

Since 1963 size paid 1.5% a year, value 3.8% and momentum 7.1%. We count half, because [McLean and Pontiff](https://doi.org/10.1111/jofi.12365) found that 97 such patterns
paid 58% less after they were published.

**Analysts.** We checked 155,990 targets from 276 firms on 606 companies against the share price a year later.

- A typical target was **19.9%** away.
- **Newer targets are better.** Letting a target's weight halve every 90 days cut the average miss from 22.8% to 21.7% (2013-2018) and from 28.6% to 28.0% (2019-2025).
- **Firms differ by 1 to 2 points.** Among the 25 with enough targets in both periods, good ones partly stayed good (rank correlation .40). Weighing firms by their record changed the average miss
  by 0.01 points at most. The app does it a little, and shows each firm's usual miss.
- **Small firms weren't worse** than the rest (2,902 targets).
- **Why 20%.** Mixed with a steady 5% a year, which is about what the formula expects, 0 to 10% was best in 2013-2018 (19.8%) and 20% in 2019-2025 (26.4%, against 26.5% without). All the differences are tiny, and the choice was made with these years in view.

Targets start in 2012, so they count in 79% of the one-year forecasts from 2013 on and in none of the older ones. Firms' records are the ones known at the start of each year.
Yahoo's list of firms is often weeks older than its plain average. When its newest target is over 30 days old, the app takes how far the weighting moves the list's own average and moves today's plain average by the same. With fewer than 5 firms it uses the plain average.

### Which mix of swings?

Chosen on forecasts from 1996 to 2010, which had all played out by the end of 2011.

| Expected volatility, one year ahead (3,957 forecasts) | Held the real price (goal 80%) | Score against the app's (95% interval) |
|---|---|---|
| **The app's mix (50 / 20 / 30)** | 81.2% | |
| The same, made 5% narrower | 78.8% | 0.2% better (-0.3 to 0.6) |
| Equal parts | 81.4% | 0.1% worse (-0.4 to 0.2) |
| The same, as a plain average | 82.0% | 1.0% worse (-1.4 to -0.6) |
| No typical stock (71 / 29 / 0) | 79.3% | 3.2% worse |
| Last 3 months only | 78.7% | 3.5% worse |
| Typical stock only | 81.0% | 4.9% worse |
| Last year only | 80.3% | 5.6% worse |

Mixing matters. The exact weights don't: equal parts did as well, within luck.

| Expected return, same forecasts | Score against the app's (95% interval) | Middle typically missed by |
|---|---|---|
| **CAPM + size, value and momentum (the app, without analysts)** | | 21.4% |
| CAPM alone | 0.5% better (0.3 to 0.7) | 21.5% |
| The same return for every stock (beta of 1) | 0.5% better (0.2 to 0.7) | 21.3% |
| Bond yield only | 0.5% worse (-1.6 to 0.6) | 22.5% |
| The stock's own last 3 years continue | 16.7% worse (-20.3 to -13.3) | 23.4% |

So what matters is not assuming that the past repeats. Among the sensible choices, no one stands out.

### More about the range

**Why 80%.** A range that never missed would have to run from zero to almost any price. The app shows 80% as the middle ground between
a 50% range (a coin flip) and a 95% range (rarely wrong, but very wide). On the newer years each was right at least as often as it promised.
The older years are in brackets, and there the one-year 95% range was slightly overconfident.

| Range | Goal 50% | Goal 80% | Goal 95% |
|---|---|---|---|
| 1 month | 52.0% (53.4%) | 81.4% (83.1%) | 95.3% (95.2%) |
| 3 months | 54.1% (53.3%) | 84.2% (83.1%) | 96.2% (94.5%) |
| 6 months | 56.2% (53.5%) | 84.7% (82.7%) | 96.2% (94.4%) |
| 1 year | 52.3% (50.4%) | 84.5% (81.2%) | 95.9% (93.8%) |

**Earnings days.** Free earnings dates don't go back far enough for the study above, so it leaves them out. We tested that part on the app's 50 companies from 2019 to 2026
(`forecast_study.py earnings`). They're today's winners, so only compare the columns with each other.

| Range | Forecasts | Held, without earnings days | Held, with them | Score |
|---|---|---|---|---|
| 1 month, with a report in it | 1,349 | 79.8% | 82.9% | 0.2% better |
| 1 month, no report | 3,201 | 85.2% | 82.1% | 0.3% better |
| 3 months | 1,550 | 82.1% | 81.6% | the same |
| 1 year | 350 | 77.1% | 77.1% | 0.2% worse |

So they hardly change the average result, but a month with a report gets a wider range and a month without one a narrower range, and both come closer to 80%. Expected volatility already
includes about one report every 63 trading days, so that much is taken out first.

**Crashes.** The averages hide the worst case. One-year forecasts made in 2007 and 2008 held the real price only 62% and 67% of
the time, and six-month ones made in 2008 only 60%, because almost everything fell together. The formula had even been chosen on these years.
In the newer years the worst was 2021, at 79%. The Track record page shows this.

**Risky stocks.** The one-year forecasts from 2013 on, split into three equal groups by the volatility the formula expected. The last row is part of the wild group.

| Group | Expected volatility | Held the real price (goal 80%) | Ended below / above | Older years | Typical width |
|---|---|---|---|---|---|
| Calm | under 24.0% | 85.1% | 7% / 8% | 82.6% | 57 points |
| Normal | 24.0 to 29.7% | 84.6% | 7% / 8% | 78.0% | 73 points |
| Wild | over 29.7% | 83.8% | 7% / 9% | 83.0% | 96 points |
| The wildest | over 45% (169 forecasts) | 83.4% | 2% / 15% | 84.4% | 138 points |

The older years are split into thirds at their own cut points. For the wildest stocks the range is so wide that it says little.

**What drives the range, and what caused a miss.** `stockapp/risk.py` splits a stock's swings into three parts, using 2 years of 5-day moves: the whole market (beta² × the market's variance), its
industry (a fund such as SMH for chip makers, after taking out the market) and the company itself. The parts add up to 100%. Each past miss is split the same way, and the largest part is called its main cause.
A large stock is part of its own index and fund, so it's taken out of each one where it's among the ten largest holdings (`stockapp/fund_weights.json`). An industry that moved the opposite way gets 0%
of the swings. The split explains the range after the fact and doesn't change it.

**Limits.** Only companies in the S&P 500 were tested, so the results may not carry over to the Canadian stocks in the app.
Free price data leaves out some companies that went bust or were bought, so the real result would be a little worse.
One-year forecasts made a month apart overlap, so there's less independent evidence than the counts suggest, and the one-year intervals above are a little too narrow.
The analysts' past targets are for companies in the list we could still find on Yahoo.

## 2. The valuation

```bash
python research/growth_study.py             # how fast sales growth fades
python research/valuation_study.py          # profit margins
python research/weights_study.py            # weights, peers and the return on new money (run forecast_study.py first)
python research/weights_study.py --today    # the app's DCF against today's price for the 50 big companies
python research/multiples_study.py          # P/E and EV/EBITDA against today's prices
```

### Sales growth

The old rule took a third of next year's expected growth and two thirds of a typical 4%, every year. That was far too low for a company like NVIDIA, which has grown fast before.
SEC filings show why. These are the middle companies with sales over $1 billion, starting in 2011 to 2020:

| Growth in the next five years | Year 1 | Year 2 | Year 3 | Year 4 | Year 5 |
|---|---|---|---|---|---|
| Growing over 20%, and did so in the last year and the last 3 years too | 34% | 19% | 15% | 14% | 12% |
| Growing over 20%, but under 10% the year before | 31% | 12% | 1% | 2% | 6% |
| Everyone else | 3% | 4% | 4% | 4% | 4% |

**The rule.** Year 1 is what analysts expect next year. After that, a fifth of what's above the company's *lasting rate* is left each year.
The lasting rate is 4%, plus 0.3 times the growth it has already proven: the lower one of its growth last year and over the last 3 years, counted up to 40%.
NVIDIA in December 2026 goes 72%, 27%, 18%, 16%, 16%, an average of 28.4% a year.

| Average miss in years 2 to 5, points a year | All, 2011-2016 starts | All, 2017-2020 starts | Proven fast growers, 2011-2016 | 2017-2020 |
|---|---|---|---|---|
| **The app** | 6.8 | **6.1** | **11.0** | **8.4** |
| The old rule | **6.6** | 7.2 | 11.3 | 9.0 |
| 4%, whatever it has proven | 6.7 | 6.4 | 13.2 | 11.6 |
| Next year's growth lasts | 10.1 | 13.4 | 19.2 | 20.7 |

It's better for proven fast growers and in the later years, and slightly worse for everyone in the earlier ones. There are 259 cases of proven fast growers, so that part rests on little data.
The study uses what growth turned out to be in year 1, because free data has no old analyst forecasts, so years 2 to 5 are the fair test.

### Profit margins

US companies with sales of at least $5 billion.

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
| [McKinsey](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/the-right-role-for-multiples-in-valuation) | Pick peers with similar growth and return on capital, even if few, and use forward multiples. It prefers a DCF as the main method. It also calls P/E flawed, because debt and one-off items distort it, and prefers EV/EBITA. We use P/E because beginners can follow it, and average it with EV/EBITDA |
| [Ben-David and Chinco, NBER 2024](https://www.nber.org/system/files/working_papers/w32942/w32942.pdf) | In 513 analyst reports, 74.1% priced a stock against its peers, 63.5% against its own past P/E and 30.2% with a DCF or dividend model. **The starting weights come from here** |
| [CFRA on Apple, March 2026](https://go.cfraresearch.com/hubfs/Events/FUND_LGen_stockreport_AAPL_20260324.pdf) | A $310 target at 32.5 times expected profit, against a usual 28 to 29 times, with a DCF as support |
| [Yin, Peasnell and Hunt](https://www.research.lancs.ac.uk/portal/en/publications/how-do-sellside-analysts-obtain-priceearnings-multiples-to-value-firms(27f8ea5b-42ef-4857-99fe-79165f84dfb4).html) | Analysts start from a firm's own past multiple, then go higher for better growth and lower for more risk |
| [OTP Bank's method](https://www.otpbank.hu/static/elemzesikozpont/other/elemzesek/12826_equityvaluationmethodology.pdf) | A target can be a weighted average, and the reason for the weights must be explained |
| [Henry Fund, University of Iowa, on Apple, Nov 2025](https://henryfund.tippie.uiowa.edu/sites/henryfund.tippie.uiowa.edu/files/2025-11/f25_AAPL.pdf) | 50% DCF, 30% dividends, 20% peers. Its DCF gave $206 when the price was about $270 |

**The default weights come from the study of analysts, not from our test.** 74.1% of 513 reports used peers, 63.5% the stock's own past and 30.2% a DCF or dividend model. Scaled to 100% in steps of 5, that's 45%, 35% and 20%.
The study counts how often each method is used, not how much weight it gets, so the scaling is our own step. Every company starts there, because one rule with a stated source is easier to explain than several fitted ones.
Analyst targets start at 0%, because they're built from the same methods and would count them twice.

Then we checked the weights on 562 US companies (3,461 company-years, priced in March 2011 to 2025). The tables show the middle gap to the share price, as a log ratio: .30 is about 35%. Lower is closer.
On the 395 companies (2,332 company-years) where all three methods have an answer:

| Weights: DCF / peers / own past | Under 10% growth, 2011-2018 | 2019-2025 | All years | Over 10%, 2011-2018 | 2019-2025 | All years | Over $100B, all years |
|---|---|---|---|---|---|---|---|
| 100 / 0 / 0 | .296 | .358 | .334 | .425 | .464 | .457 | .336 |
| 0 / 100 / 0 | .245 | .327 | .302 | .333 | .350 | .347 | .268 |
| 40 / 60 / 0 | .242 | .306 | .277 | .318 | .372 | .361 | .264 |
| **20 / 45 / 35 (the app)** | .193 | .254 | **.227** | .268 | .305 | **.293** | **.183** |
| A third each | .202 | .263 | .238 | .270 | .299 | .296 | .191 |
| 10 / 45 / 45 | .187 | .246 | .222 | .255 | .287 | .277 | .183 |

- **Three methods beat one or two. The exact weights hardly matter.**
- **Part of the gain is built in.** A usual P/E comes from the stock's own old prices, so it follows the price more than the other two. It also can't tell if a stock was always too expensive.
- **For banks and insurers it made no clear difference:** .179 against .185 to .188 without the own P/E for banks, and .201 against .195 to .212 for insurers. They start at the same weights as everyone else.
- **Close to the price isn't the same as right.** No mix could tell which stocks would beat the index over the next 1, 3 or 5 years (rank correlations between -.06 and .00).

**The stock's own usual P/E** is the middle P/E of the last 5 years, once a month, times the profit per share of the last 4 reported quarters. It needs 12 quarters. Months with a loss, a P/E under 4 or one over 100 are skipped, and if that's more than
4 in 10 the method drops out. It also drops out when the company reports in another currency than its share price, or when analysts expect over twice or under half the profit of those 4 quarters, because then they weren't a normal year. That limit is a judgement.

**Peers use two price tags: forward P/E and EV/EBITDA.** P/E ignores debt, and EV/EBITDA counts it. On 505 companies (2,886 company-years), the average of the two came closer to the share price than P/E alone:

| Gap to the share price, middle / average | 2011-2018 | 2019-2025 | Over $100B | Over 10% growth | All |
|---|---|---|---|---|---|
| Peers, P/E only | .299 / .395 | .373 / .461 | .240 / .332 | .391 / .480 | .339 / .437 |
| **Peers, half and half (the app)** | .270 / .343 | .345 / .429 | .239 / .320 | .374 / .457 | .317 / .398 |
| Fair value, P/E only | .243 / .335 | .317 / .403 | .200 / .284 | .384 / .456 | .291 / .379 |
| **Fair value, half and half (the app)** | .226 / .309 | .312 / .388 | .202 / .282 | .371 / .445 | .278 / .360 |

On a single day, December 26, 2026, it didn't help: for 382 S&P 500 companies compared with their whole industry, forward P/E alone was 24% off, EV/EBITDA 35% and the average 28%. For the 93 over $100 billion, P/E and the average tied at 27%.
We went with the 15 years. Banks and insurers use P/E only, because debt is their raw material.

**How far to trust one value.** Past the first limit the app says the value is shaky, and past the second that there's no reliable one. Banks sit closer to their value than other companies do.

| Times away from the price | 3 in 4 values were closer than | 92 in 100 were closer than | Limits in the app |
|---|---|---|---|
| Companies | 1.68 | 2.35 | 1.7 and 2.35 |
| Banks | 1.38 | 1.60 | 1.4 and 1.6 |
| Insurers | 1.51 | 1.89 | 1.5 and 1.9 |

It also says shaky when the methods are over 2 times apart (35% of cases), because those missed by .349 against .248 for the rest, or when today's P/E is over 1.5 times away from the usual one. After a loss in the last 4 years every mix missed by far more,
so the app says plainly that the value isn't reliable. Brokers such as Goldman Sachs use the limits for banks. Berkshire Hathaway uses the ones for insurers, though it also owns railways and factories, so treat its value with extra care.

### The DCF

It starts from this year's expected sales, follows the growth and margin rules above, and uses debt and cash from the newest quarter, without leases. These choices need a reason:

- **Return on new money after year 10** starts at 15%, or 20% with margins above 20%. Six to ten years on, big companies earned 13% to 24%, and 18% to 32% with high margins. The ranges depend on how missing takeover figures are treated.
- **When sales jumped over 20% this year and analysts expect them to fall next year,** the margin is the last 12 months'. That pattern usually means a price moved, such as oil's, and margins move with it. The page calls those values shaky.
- **Banks and insurers** get a model of the profit they earn above what owners ask for, on common equity. In our test it has 15 banks (164 company-years) and 40 insurers (387), without health plans.

On December 26, 2026 the middle DCF for the 45 big non-banks was **0.83 times the price**, and 15 of them were above it. We don't bend the numbers to close the gap. A gap below has become normal. These are the middle values for US companies worth over $100 billion in the same test:

| March of | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DCF ÷ price | 1.39 | 1.13 | 1.44 | 1.14 | 0.79 | 1.07 | 1.43 | 0.90 | 0.85 | 1.06 | 0.82 | 0.69 |
| P/E | 17 | 20 | 19 | 21 | 28 | 22 | 22 | 33 | 26 | 26 | 28 | 31 |
| 10-year rate | 2.7% | 1.9% | 1.8% | 2.4% | 2.7% | 2.4% | 0.7% | 1.7% | 2.3% | 3.5% | 4.2% | 4.2% |

### Peers

`stockapp/peers.json` lists two to four rivals for each of the app's 66 companies: what they compete in, why they were picked, a source with a link, and who we left out and why.
Most sources are the company's own annual report. For 123 of the 194 pairs, the source names the other company, sometimes only as a peer for pay or performance. The rest are our judgement. Share prices play no part.

The page then checks each peer on four things: the same business (same industry on Yahoo Finance, or a rival from our list), a size between half and twice, next year's expected growth within 5 points, and margin within 5 points (return on equity for banks).
Each peer counts once for every check it passes. One that passes none doesn't count, and with fewer than two there's no peer value. A peer over 5 times bigger or smaller, or over 30 points apart in margin, counts once at most. A P/E or EV/EBITDA over 100 is left out.
Three ticks make a close match, if one of them is the business and the size and margin aren't far apart.

On December 26, 2026, 161 of the 194 peers passed at least two checks, and 20 of the 66 companies had no close match, among them Microsoft, NVIDIA, Amazon, Tesla and Coca-Cola. The page then says what keeps the closest one from matching. They're the real rivals, but no company is quite like them.

**How the peers are averaged** hardly matters. With the app's weights, once per check passed missed by .288, the middle peer by .286 and a plain average by .287. We use the first because the reader can see how much each peer counts.

Every forward P/E covers the next 12 months. Yahoo's own is for the next financial year, which ends at a different time for each company, so comparing those would mix periods.
For companies that report in another currency than they trade in, Yahoo mixes the two, so there we keep its own number.

### Limits

- Most companies that failed or were bought are missing, which flatters the results.
- Past sales growth stands in for the analyst forecasts the app uses, and trailing P/E for forward P/E. The past DCFs leave out long-term investments.
- Filings can include later corrections, and only 11 to 48 companies a year were worth over $100 billion.

## 3. The scorecard

```bash
python research/scale_study.py             # what S&P 500 companies look like, writes stockapp/good_numbers.json
python research/scale_study.py --weights   # which qualities paid since 1963
python research/scale_study.py --check     # what the scorecard says about all of them
```

**What counts as good.** 487 S&P 500 companies in December 2026. The middle one scores 50, one that beats 9 in 10 scores 100 and one that loses to 9 in 10 scores 0. Value, growth, profitability and financial strength are compared inside the company's own sector,
with banks and insurers as their own groups. Momentum, stability and income are compared with everyone. These numbers say what's normal today, which isn't always healthy. The same data gives the "typical" values on the Financials page.

**Why the Balanced weights aren't equal.** From Ken French's data library: the top fifth of US stocks on each quality, July 1963 to October 2026, a year, beyond what their market risk explains and before trading costs.

| Quality | Extra a year since 1963 (t-stat) | Since 1995 (t-stat) | Best mix since 1963, with hindsight | Balanced |
|---|---|---|---|---|
| Profitability | +1.4% (2.7) | +2.0% (2.7) | 32% | 25% |
| Momentum | +3.7% (3.6) | +1.6% (1.1) | 29% | 20% |
| Value | +3.3% (3.1) | +2.7% (1.6) | 12% | 15% |
| Stability | +2.1% (2.9) | +3.4% (2.8) | 12% | 15% |
| Growth | -1.9% (-2.5) | -2.1% (-1.8) | 0% | 10% |
| Financial strength | not tested | not tested | | 10% |
| Income | +2.9% (2.4) | +3.1% (1.6) | 14% | 5% |

We went about halfway from equal shares to the best mix, because the past flatters its own winners. Per unit of risk Balanced did about 9% better than equal shares since 1963 (0.72 against 0.66). That's on the same years the weights were chosen from, so expect less.
**Growth here is growth in what the company owns** (its assets), because that's what the library has. It isn't the same as growing sales or profit, which is what the scorecard measures, so treat that row with care.

The other styles follow what others measure: [S&P's growth and value indexes](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-us-style.pdf), [S&P's quality index](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-quality-indices.pdf), and studies that found
rising prices work best together with rising profit. Their exact percentages are our judgement.

**The rules.** With no limit on a weight, everything on a company's best quality gives 96% of them a score of 60 or more. So a high match also needs no quality under 15, and 60 or more in at least 4 of the 7 styles. With both rules 17% are a high match with that kindest mix, the same as with Balanced,
and none of them scores under 54 with Balanced.

**Limits.** The scorecard as a whole isn't backtested, because free data has no old versions of the accounts. A sector can hold very different businesses: pipelines are compared with all energy companies.

## 4. Beating the index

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
