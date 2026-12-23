"""The Learn section: a short course, the assumptions write-up and interview practice."""

LESSONS = [
    {"title": "What you're actually buying",
     "body": "A share is a slice of a business. Its price tells you what one slice costs, not whether the "
             "business is big, small, cheap or expensive. For size, use market cap. For cheap or expensive, "
             "you need to know what the business earns.",
     "try": "Open **Overview** and find the market cap. Then switch to a stock with a higher share price. Is it a bigger company?",
     "terms": ["price", "market_cap", "eps"],
     "q": "Stock A trades at $500 and stock B at $20. Which company is bigger?",
     "options": ["A", "B", "You can't tell from the price"], "answer": 2,
     "why": "You also need the number of shares. Market cap = price × shares."},
    {"title": "Is the business any good?",
     "body": "Three statements describe a company. The income statement shows profit, the balance sheet shows what "
             "it owns and owes, and the cash flow statement shows money moving. They have to agree. Profit "
             "that never turns into cash is a warning sign.",
     "try": "Open **Financials** and look for anything marked with a warning. Can you explain it?",
     "terms": ["checks", "cash_conv", "roic"],
     "q": "A company reports $100M of profit but only $20M of operating cash. What do you do?",
     "options": ["Ignore it, profit is what counts", "Find out why", "Assume it's fraud"], "answer": 1,
     "why": "It might be fine (customers pay next month) or not (sales that may never be collected)."},
    {"title": "What is it worth?",
     "body": "Analysts work on this from two directions. Comps ask what similar companies cost. A DCF adds up the cash the "
             "business might produce and converts it to today's money. Both are estimates, so look at ranges "
             "and ask what would have to be true.",
     "try": "Open **DCF** and raise the discount rate by one point. How much of the value disappears?",
     "terms": ["pe", "wacc", "terminal", "reverse_dcf"],
     "q": "Your DCF says $120 and the stock trades at $100. What's the best next step?",
     "options": ["Buy it, it's 20% off", "Check which assumption creates the gap", "Decide the market is wrong"], "answer": 1,
     "why": "Millions of people see that same price. Usually an assumption explains the gap."},
    {"title": "Risk is a range, not a number",
     "body": "Nobody knows next year's price. What you can estimate is a sensible range. A simulation draws thousands "
             "of possible futures and shows how spread out they are. The spread is the useful part, not the middle.",
     "try": "Open **Forecast & risk** and move the horizon from 1 month to 1 year. What happens to the range?",
     "terms": ["volatility", "monte_carlo", "pct_range", "var"],
     "q": "A stock falls 50%. What gain gets you back to where you started?",
     "options": ["50%", "75%", "100%"], "answer": 2, "why": "$100 falls to $50, and $50 has to double to reach $100."},
    {"title": "Compared to what?",
     "body": "A fund that holds the whole market is cheap and needs no skill. It's the bar every idea has to clear. "
             "Most professionals fail to clear it over long periods, which is why many people simply own the index.",
     "try": "Open **Backtest** and compare this stock with the index over each period. Look at the worst drops too.",
     "terms": ["benchmark", "alpha", "sharpe"],
     "q": "Your stock made 15% while the index made 20%. How did you do?",
     "options": ["Well, I made 15%", "Worse than doing nothing clever", "Can't tell"], "answer": 1,
     "why": "The index would have earned more with less risk from any one company."},
    {"title": "How backtests fool people",
     "body": "It's easy to find a rule that would have worked in the past. Test enough of them and one will look "
             "brilliant by luck. Honest tests use only what was known then, hold back data to judge on, and compare with "
             "something simple.",
     "try": "In **Backtest**, run all 50 stocks and read part 5. Did learning from old mistakes help on new data?",
     "terms": ["lookahead", "overfit", "oos", "survivor"],
     "q": "A friend's strategy beat the market every single year in a backtest. Your first thought?",
     "options": ["Ask to join", "Look for a mistake in the test", "Copy it with half your money"], "answer": 1,
     "why": "Results that smooth usually mean future information leaked in or the rule was tuned to fit."},
    {"title": "Before you put in real money",
     "body": "Money you'll need within a few years generally doesn't belong in stocks, because you may have to sell after a drop. "
             "Spreading it across many companies removes the risk of one failure. Fees and trading "
             "costs are among the few things you control.",
     "try": "Use the **fees** tool below. Compare 0.1% a year with 2%.",
     "terms": ["diversify", "drawdown", "total_return"],
     "q": "Which of these can an ordinary investor actually control?",
     "options": ["Next year's market return", "Fees and diversification", "When crashes happen"], "answer": 1,
     "why": "Fees, spreading your risk and how long you stay invested are up to you. Returns aren't."},
]

LIMITS = [
    ("News it hasn't seen", "Lawsuits, takeovers, new products, a CEO leaving. The range only knows how the stock has moved before."),
    ("Crashes that have no precedent", "Shocks are redrawn from this stock's last 3 years. If nothing terrible happened then, the range is too calm."),
    ("Changes in the business", "Beta and volatility come from the past. A company that has just transformed itself isn't its old self."),
    ("Which direction it goes", "The middle of the range is a standard formula, not an insight. The width is the part that gets tested."),
    ("Companies that disappeared", "The list is today's 50 largest, so past results are flattering. That's survivorship bias."),
    ("Restated numbers", "Free sources give financials as they stand now, not as first published. So the backtest uses prices and earnings dates, never past financial statements."),
    ("Taxes, spreads and currency", "Returns are before tax, in the stock's trading currency. Only the 50-stock portfolio test includes a trading cost (0.1%)."),
]

INTERVIEW = [
    ("Walk me through your project.",
     "It values a stock two ways (comps and a DCF), simulates a range of future prices, then tests whether those ranges were right in the past. "
     "The part I'd point to is the accuracy score: an 80% range should be right 80% of the time, so I measured it."),
    ("Why CAPM and not the stock's past return?",
     "Past return is a very noisy guide to future return. A stock that doubled would be forecast to double again. CAPM ties the expected return to risk: the bond yield plus beta times the equity risk premium."),
    ("What does GARCH add?",
     "Volatility comes in clusters. A single flat number is too wide in calm markets and too narrow in rough ones. GARCH starts from today's conditions and drifts back to the long-run average."),
    ("How do you know you didn't overfit?",
     "The correction is learned on the older 60% of tests and judged on the newer 40%. It's only used if it helped on the newer part. The app shows both results even when learning didn't help."),
    ("How did you avoid look-ahead bias?",
     "Each forecast only receives data up to its date. Earnings released after the close count from the next day. The equity risk premium is the one published at the time. A unit test changes all the future data and confirms the forecast stays the same."),
    ("Does it beat the market?",
     "It isn't built to. I report the comparison with the index either way. A small student project claiming to beat the market would worry me more than one that doesn't."),
    ("What's the weakest part of your DCF?",
     "Terminal value. It's often more than half the total and depends on long-term growth and the discount rate. That's why I show a sensitivity table, scenarios and a reverse DCF, not just one number."),
    ("Why treat banks differently?",
     "For a bank, debt is raw material, not just funding. Free cash flow and WACC stop being meaningful, so I use book value plus excess returns."),
    ("What would you do with more time or money?",
     "Buy point-in-time fundamentals and historical index membership. Those would remove survivorship bias and let me backtest the valuation side too."),
]
