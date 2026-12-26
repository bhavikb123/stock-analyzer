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
- Shape: 5,000 futures built from the stock's own past daily surprises, with bigger moves on earnings days (tested separately, below).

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

**The result on years it had never seen.** Ranges and results are total returns, with dividends counted in both. The app takes the dividend yield out before it shows a share price.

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

**Earnings days.** Free earnings dates don't go back far enough for the study above, so it leaves them out. We tested that part on the app's 50 companies from 2019 to 2026
(`forecast_study.py earnings`). They're today's winners, so only compare the columns with each other.

| Range | Forecasts | Held, without earnings days | Held, with them | Score |
|---|---|---|---|---|
| 1 month, with a report in it | 1,349 | 79.8% | 82.9% | 0.2% better |
| 1 month, no report | 3,201 | 85.2% | 82.1% | 0.3% better |
| 3 months | 1,550 | 82.1% | 81.6% | the same |
| 1 year | 350 | 77.1% | 77.1% | the same |

So they hardly change the average result, but a month with a report gets a wider range and a month without one a narrower range, and both come closer to 80%. Expected volatility already
includes about one report every 63 trading days, so that much is taken out first. Before December 2026 the app didn't do that for one-month ranges, and they were too wide when a report was coming (85.9%).

**The financial crisis.** The averages hide the worst case. One-year forecasts made in 2007 and 2008 held the real price only 62.1% and 67.7% of
the time (264 and 263 forecasts), and six-month ones made in 2008 only 59.3%. About 36% and 30% of the prices ended *below* the one-year range, and 2% above it,
because almost everything fell together. The formula had even been chosen on these years.
In the newer years the worst was 2020, at 78.4%. The Track record page shows this.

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
sector fund, so it's taken out of each one where it's among the ten largest holdings (`stockapp/fund_weights.json`). Smaller holdings, such as
JPMorgan in the S&P 500 at under 2%, stay in, which hardly changes the answer. Shopify is 26% of its sector fund: with it left in, the sector seemed to explain
45% of its swings, and without it 21%. A sector that moved the opposite way gets 0%. The split explains the range after the fact and doesn't change it. Each past miss is split the same way into the market, earnings days and the rest.

The middle of the one-year range was typically 17% away from the real price. The range is useful. The middle is a rough guide.

**Limits.** Only companies in the S&P 500 were tested, so the results may not carry over to the Canadian stocks in the app.
Free price data leaves out some companies that went bust or were bought, so the real result would be a little worse.
One-year forecasts made a month apart overlap, so there's less independent evidence than the counts suggest, and the one-year intervals above are a little too narrow.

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
| [McKinsey](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/the-right-role-for-multiples-in-valuation) | Pick peers with similar growth and return on capital, even if few, and use forward multiples. It prefers a DCF as the main method. It also calls P/E flawed, because debt and one-off items distort it, and prefers EV/EBITA. We use P/E because beginners can follow it, and show EV/EBITDA next to it as a check |
| [Ben-David and Chinco, NBER 2024](https://www.nber.org/system/files/working_papers/w32942/w32942.pdf) | In 513 analyst reports, 74.1% priced a stock against its peers, 63.5% against its own past P/E and 30.2% with a DCF or dividend model. **The starting weights come from here** |
| [CFRA on Apple, March 2026](https://go.cfraresearch.com/hubfs/Events/FUND_LGen_stockreport_AAPL_20260324.pdf) | A $310 target at 32.5 times expected profit, against a usual 28 to 29 times, with a DCF as support |
| [Yin, Peasnell and Hunt](https://www.research.lancs.ac.uk/portal/en/publications/how-do-sellside-analysts-obtain-priceearnings-multiples-to-value-firms(27f8ea5b-42ef-4857-99fe-79165f84dfb4).html) | Analysts start from a firm's own past multiple, then go higher for better growth and lower for more risk |
| [OTP Bank's method](https://www.otpbank.hu/static/elemzesikozpont/other/elemzesek/12826_equityvaluationmethodology.pdf) | A target can be a weighted average, and the reason for the weights must be explained |
| [Henry Fund, University of Iowa, on Apple, Nov 2025](https://henryfund.tippie.uiowa.edu/sites/henryfund.tippie.uiowa.edu/files/2025-11/f25_AAPL.pdf) | 50% DCF, 30% dividends, 20% peers. Its DCF gave $206 when the price was about $270 |

Our test valued 562 US companies (3,461 company-years, priced in March 2011 to 2025) with the app's DCF and with the P/E of the three most alike companies in their industry.
As in the app, each peer counts once for every check it passes, and once at most if it's over 5 times bigger or smaller or over 30 points apart in margin.
That last limit is a judgement too: it hardly changed this test, but without it American Express, with a 19% margin, was 40% of Visa's peer value, with 66%. The table shows the middle gap to the share price. Lower is closer.

| Weight on the DCF | 0% | 10% | 20% | 30% | 40% | 50% | 60% | 80% | 100% |
|---|---|---|---|---|---|---|---|---|---|
| Growing under 10% a year (2,367) | .321 | .308 | .300 | .298 | **.295** | .299 | .301 | .316 | .350 |
| - no close peer (754) | .340 | .326 | .316 | .313 | **.301** | .311 | .316 | .338 | .364 |
| - one or two close peers (1,236) | .316 | .302 | .292 | .291 | .288 | **.287** | .290 | .300 | .334 |
| - three close peers (377) | .292 | **.278** | .281 | .297 | .295 | .310 | .319 | .341 | .380 |
| Growing over 10% a year (1,094) | **.384** | .384 | .394 | .397 | .398 | .405 | .414 | .447 | .515 |
| - no close peer (523) | **.418** | .425 | .450 | .453 | .464 | .472 | .473 | .511 | .586 |
| - one or two close peers (478) | .399 | .381 | **.374** | .376 | .380 | .379 | .387 | .393 | .458 |
| - three close peers (93) | **.201** | .203 | .206 | .222 | .233 | .251 | .291 | .358 | .417 |
| A loss in the last 4 years (319) | .435 | **.424** | .456 | .445 | .450 | .448 | .449 | .501 | .558 |

Bold marks the smallest gap in each row. With two methods, 10% to 50% DCF was within about one point of the best for slower growers, and less was better for fast ones. So moving weights around hardly helped. A third method did.

**The third method: the stock's own usual P/E.** Analysts compare a stock with its own past nearly as often as with its peers, and the app didn't. It takes the middle P/E of the last 5 years, once a month, times the profit per share of the last 4 reported
quarters. It needs 12 quarters, and months with a loss, a P/E under 4 or one over 100 are skipped. If more than 4 months in 10 are skipped, or the company reports in another currency than its share price, the method drops out.
It also drops out when analysts expect over twice the profit of those 4 quarters, or under half. Then they weren't a normal year: Merck earned $3.12 a share after two loss-making quarters, with $8.86 expected. That limit is a judgement we couldn't test, because old estimates aren't free.

**The starting weights come from the study, not from the test.** 74.1% of 513 reports used peers, 63.5% the stock's own past and 30.2% a DCF or dividend model. Scaled to 100% in steps of 5, that's 45%, 35% and 20%. The study counts how often each
method is used, not how much weight it gets, so the scaling is our own step. Every company starts there, because one rule with a stated source is easier to explain than several fitted ones.
The page then shows whether each method suits the company: a steady operating margin and growth under 10% for the DCF, a close match among the peers, and growth and a P/E close to their past for the own P/E.

Then we checked it on 395 companies (2,331 company-years) where all three have an answer. Middle gap to the share price:

| Weights: DCF / peers / own past | Under 10% growth, 2011-2018 | 2019-2025 | All years | Over 10%, 2011-2018 | 2019-2025 | All years |
|---|---|---|---|---|---|---|
| 40 / 60 / 0 (before, slower growers) | .258 | .314 | .288 | .298 | .374 | .365 |
| 20 / 80 / 0 (before, fast growers) | .271 | .319 | .299 | .308 | .368 | .359 |
| **20 / 45 / 35 (the app)** | .205 | .259 | **.237** | .278 | .312 | **.305** |
| A third each | .217 | .268 | .241 | .283 | .314 | .309 |
| 10 / 45 / 45 | .208 | .249 | .233 | .261 | .286 | .282 |

- **Part of the gain is built in.** A usual P/E comes from the stock's own old prices, so it follows the price more than the other two. It also can't tell if a stock was always too expensive.
- **For banks and insurers it made no clear difference:** .179 against .185 to .188 for banks (13 of the 15 have enough history), and .201 against .195 to .212 for insurers (33 of 40).
- **It fails when buyers change their minds.** In December 2026 Salesforce cost 9 times its profit, against 31 usually, so this method says it's worth 3.6 times its price. The page then says the value is shaky and why. Dropping such cases didn't make the test closer.
- **After a recent loss, every mix missed by about half again as much.** So the app says plainly that the value isn't reliable.
- **Far from the price with no close peer means "not reliable".** The limit is the distance 3 in 4 values stayed within. It's a judgement.

**Growth is what analysts expect next year.** Before, the peer check used the latest quarter's growth. Forward P/E looks ahead, so growth should too. Across 128 companies in the app in December 2026, the rank correlation between forward P/E and
growth was .40 with next year's expected sales growth and .02 with the latest quarter's. For margin it was .03, so margin says how alike two businesses are more than what they should cost. The test above still uses past growth, because old estimates aren't free.

**Apple's peers.** Google passes three of the four checks and Microsoft two. We also looked at Meta (sells ads, margin fits), Amazon (size fits), Samsung (Yahoo has no forward P/E), and Sony, Dell and HP (tiny next to Apple).

**How the peers are averaged.** A plain middle value ignored how alike they were. In 21 of the app's 45 three-peer lists, the least alike peer set the number. Now each one counts once per check it passes. A company that passes none doesn't count, and with fewer than two that do, there's no peer value.

| With the app's weights | 2011-2018 | 2019-2025 | All years |
|---|---|---|---|
| **Once per check passed** | .239 | .304 | .284 |
| The middle one | .242 | .312 | .286 |
| All the same | .245 | .312 | .284 |
| Once per check, harmonic average | .233 | .304 | .280 |

So it's about as accurate as the middle one. We use it because the reader can see how much each peer counts. The harmonic average was slightly closer, but it's harder to follow and check by hand.
A P/E over 100 is left out, as in the test. On the page, a peer over 5 times bigger or smaller counts once at most, however many checks it passes. Otherwise BJ's ($12 billion) would count the most for Costco ($467 billion).

**The model for banks and insurers** uses return on common equity: profit after preferred dividends ÷ the average equity of ordinary shareholders. For Goldman Sachs that gives a figure close to the 15% it reports. The value is then moved
forward from the report date to today, by the return owners need less the dividends paid. The test below doesn't do that, because it values each bank soon after its report.

**For banks and insurers** the test has 15 banks (164 company-years) and 40 insurers (387), without health plans. For banks nearly every mix did about equally well (.166 to .176 up to 90% for the model).
For insurers 20% to 90% was within about two points (.214 to .237). They start at the same 20 / 45 / 35 as everyone else. Analyst targets start at 0%, because they're opinions built from the same methods and would count them twice.

**How far to trust one value.** Banks sit closer to their value than other companies do, so each group has its own limits. Past the first the app says the value is shaky, and past the second that there's no reliable one.

| Times away from the price | 3 in 4 values were closer than | 92 in 100 were closer than | Limits in the app |
|---|---|---|---|
| Companies | 1.73 | 2.43 | 1.75 and 2.45 |
| Banks | 1.38 | 1.60 | 1.4 and 1.6 |
| Insurers | 1.51 | 1.89 | 1.5 and 1.9 |

It also says shaky when the methods are over 2 times apart (36% of cases), because those missed by .384 against .243 for the rest, or when today's P/E is over 1.5 times away from the usual one. Brokers such as Goldman Sachs use the limits for banks. Berkshire Hathaway uses the ones for insurers,
though it also owns railways and factories, so treat its value with extra care.

**Close to the price isn't the same as right.** No mix could tell which stocks would beat the index over the next 1, 3 or 5 years (rank correlations between -0.03 and 0.04).

### What changed in the DCF for version 5

| Change | Why | Middle value ÷ price, 45 non-banks |
|---|---|---|
| Version 4 | | 0.56 |
| Return on new money after year 10 starts at 15%, or 20% with margins above 20% (before: 3 points above the discount rate, at least 10%) | Six to ten years on, big companies earned 13% to 24%, and 18% to 32% with high margins. The ranges depend on how missing takeover figures are treated. We start a little above the low end, because failed companies are missing. Starting at 18% instead of 20% would lower Apple's DCF by about 1.5% | 0.61 |
| Time since the last annual report now counts | A report can be a year old, and the old version discounted as if it came out today | 0.58 |
| Both | | 0.64 |
| It starts from this year's expected sales. Before, next year's growth was applied to the last annual report, so this year's own growth was never counted | Analysts expected NVIDIA's sales to grow 96% this year and 72% next year. Only the 72% was used, and a year too early | |
| Growth over 40% counts as 40% (before: 60%), and margins under half the latest are left out | See the tables above | |
| Long-term investments are counted, such as Apple's $80 billion of bonds and Coca-Cola's $20 billion of stakes in its bottlers | Operating profit leaves out what they earn, so they were counted nowhere. Left out for health insurers and GE, which hold them to pay insurance claims | |
| Debt, cash and long-term investments come from the newest quarter (before: the last annual report) | They have to match today's share count. Companies borrow to buy back shares or other businesses, and the old way missed the debt. Amazon's DCF went from about $76 to $67 and Abbott's from $87 to $76 | |
| Leases aren't counted as debt | Yahoo includes them, but operating profit is already after rent, so the rent was counted twice. McDonald's DCF went from $256 to about $273. Finance leases come out too, because Yahoo doesn't always show them apart | |
| When sales jumped over 20% this year and analysts expect them to fall next year, the margin is the last 12 months' (before: the average of 3 annual reports) | That pattern usually means a price moved, such as oil's, and margins move with it. Enbridge's sales rose 41% while its margin fell from 18% to 13%, so the old way gave C$75 a share, and this gives C$38. It applies to Exxon, Chevron, Enbridge, Suncor and Canadian Natural, and the page calls those values shaky | |
| All of them | | **0.75** |

The discount rate still follows today's bond yield and market premium. Apple's DCF moved from about $146 to $176 with a price of $346, so it's still far below. NVIDIA's went above its price, and 12 of the 45 are now above.
A gap below has become normal. These are the middle values for US companies worth over $100 billion in the same test:

| March of | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DCF ÷ price | 1.64 | 1.73 | 1.36 | 1.03 | 1.25 | 1.16 | 0.75 | 1.02 | 1.30 | 0.85 | 0.80 | 0.94 | 0.76 | 0.66 |
| P/E | 17 | 18 | 17 | 20 | 20 | 21 | 28 | 23 | 22 | 34 | 28 | 27 | 30 | 31 |
| 10-year rate | 2.2% | 1.9% | 2.7% | 1.9% | 1.8% | 2.4% | 2.7% | 2.4% | 0.7% | 1.7% | 2.3% | 3.5% | 4.2% | 4.2% |
| Companies | 11 | 14 | 15 | 21 | 19 | 19 | 23 | 25 | 24 | 37 | 43 | 42 | 49 | 46 |

Prices rose faster than profits. Rates are only part of it: in 2021 they were lower than in 2012 and the DCF was already below the price. The early years hold few companies, and which ones are that big changes.
Buybacks aren't added, because they split the same value over fewer shares after spending the cash.

### Peers

For each company we list its direct rivals and count how many of the four checks below each one passes (`--peers`). Share prices and P/E ratios play no part. The list holds the two or three that pass the most.
A rival with one tick is only there when it's in the same business and few others pass two, such as Keurig Dr Pepper for Coca-Cola or AMD for NVIDIA. It counts for less.

On Dec 26, 2026, 171 of the 185 peers passed at least two checks. Oracle, AMD and Coca-Cola have fewer than two that do.

- **Apple:** Google (phones, 3 of 4) and Microsoft (computers, 2 of 4). Meta passed one check and sells ads, so it's out. Amazon passed two, but not on business.
- **Microsoft, Google and Amazon:** each other, the three big cloud companies. Apple joins for Microsoft and Google, Costco for Amazon.
- **Tesla:** GM, Toyota and BYD, the biggest maker of electric cars. All are over 5 times smaller, so nothing matches.
- **Coca-Cola:** Pepsi, Monster and Keurig Dr Pepper, the other big US drinks companies.
- **JPMorgan:** Morgan Stanley, Citigroup and Bank of America. It earns 18% a year on its owners' money, like Morgan Stanley. Bank of America earns 11%, so it counts for less, although its business is closer. A bank's P/E follows what it earns, so we kept the same rule as for everyone else.
- **Disney and Netflix:** each other. Disney adds Comcast (films and theme parks), and Netflix adds Spotify (streaming). Spotify isn't used for Disney, because the two hardly compete.
- **Home Depot:** Lowe's and Floor & Decor. TJX passed two checks, but sells mostly clothes.
- **Canadian banks:** each other. They're so alike that nearly every pair passes all four.
- **Shopify:** Amazon and eBay, where small shops can sell instead. MercadoLibre passed no check.

A tick on the page needs the same industry on Yahoo Finance (or a place on our short list of direct rivals from other industries, `RIVALS` in `stockapp/tickers.py`), a size between half and twice,
next year's expected growth within 5 points, or margin within 5 points (return on equity for banks). Three ticks make a close match if one of them is the business, unless one company is more than 5 times the size of the other or their margins are over 30 points apart.
On Dec 26, 2026, 18 of the 66 companies had no close match, among them Microsoft, NVIDIA, Amazon, Tesla and Coca-Cola. The page then says what keeps the closest one from matching.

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
