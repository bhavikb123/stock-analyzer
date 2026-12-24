"""The Learn page's course, and the limits listed on the Method page."""

LESSONS = [
    {"title": "What you're actually buying",
     "body": "A share is a slice of a business. Its price tells you what one slice costs, not whether the "
             "business is big, small, cheap or expensive. For size, use market cap. For cheap or expensive, "
             "you need to know what the business earns.",
     "try": "Open **Summary** and find the market cap. Then switch to a stock with a higher share price. Is it a bigger company?",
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
     "try": "Open **Valuation**, then the DCF tab, and raise the discount rate by one point. How much of the value disappears?",
     "terms": ["pe", "wacc", "terminal", "reverse_dcf"],
     "q": "Your DCF says $120 and the stock trades at $100. What's the best next step?",
     "options": ["Buy it, it's 20% off", "Check which assumption creates the gap", "Decide the market is wrong"], "answer": 1,
     "why": "Millions of people see that same price. Usually an assumption explains the gap."},
    {"title": "Risk is a range, not a number",
     "body": "Nobody knows next year's price. What you can estimate is a sensible range. A simulation draws thousands "
             "of possible futures and shows how spread out they are. The spread is the useful part, not the middle.",
     "try": "Open **Forecast** and move the horizon from 1 month to 1 year. Then play a few rounds in the **Practise** tab. Are your own ranges wide enough?",
     "terms": ["volatility", "monte_carlo", "pct_range", "var"],
     "q": "A stock falls 50%. What gain gets you back to where you started?",
     "options": ["50%", "75%", "100%"], "answer": 2, "why": "$100 falls to $50, and $50 has to double to reach $100."},
    {"title": "Compared to what?",
     "body": "A fund that holds the whole market is cheap and needs no skill. It's the bar every idea has to clear. "
             "Most professionals fail to clear it over long periods, which is why many people simply own the index.",
     "try": "Open **Track record** and compare this stock with the index over each period. Look at the worst drops too.",
     "terms": ["benchmark", "alpha", "sharpe"],
     "q": "Your stock made 15% while the index made 20%. How did you do?",
     "options": ["Well, I made 15%", "Worse than doing nothing clever", "Can't tell"], "answer": 1,
     "why": "The index would have earned more with less risk from any one company."},
    {"title": "How backtests fool people",
     "body": "It's easy to find a rule that would have worked in the past. Test enough of them and one will look "
             "brilliant by luck. Honest tests use only what was known then, hold back data to judge on, and compare with "
             "something simple.",
     "try": "In **Track record**, test all 50 stocks and open the Learning tab. Did learning from old mistakes help on new data?",
     "terms": ["lookahead", "overfit", "oos", "survivor"],
     "q": "A friend's strategy beat the market every single year in a backtest. Your first thought?",
     "options": ["Ask to join", "Look for a mistake in the test", "Copy it with half your money"], "answer": 1,
     "why": "Results that smooth usually mean future information leaked in or the rule was tuned to fit."},
    {"title": "Before you put in real money",
     "body": "Money you'll need within a few years generally doesn't belong in stocks, because you may have to sell after a drop. "
             "Spreading it across many companies removes the risk of one failure. Fees and trading "
             "costs are among the few things you control.",
     "try": "Open the **Calculators** tab and try the fees one. Compare 0.1% a year with 2%.",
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
    ("Restated numbers", "Yahoo gives financials as they stand now, not as first published. So the backtest uses prices and earnings dates, never past financial statements. US filings with their original dates are free from the SEC, but this tool doesn't use them yet."),
    ("Taxes, spreads and currency", "Returns are before tax, in the stock's trading currency. Only the 50-stock portfolio test includes a trading cost (0.1%)."),
]
