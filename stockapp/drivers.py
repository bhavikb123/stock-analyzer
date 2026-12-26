"""What analysts look at when they estimate a company's profit, and what each one does to it."""
from __future__ import annotations

# Extra lines for the company's own industry: (words to find in Yahoo's industry or sector name, lines). The first match is used.
OWN = (
    (("semiconductor",), [("Chip demand and supply", "Sales jump when customers build data centres or phones, and fall when they have too many chips in stock")]),
    (("consumer electronics",), [("New models", "A popular new device brings in buyers who were waiting to upgrade")]),
    (("software", "information technology"), [("Subscriptions and renewals", "Customers who pay every year and stay make next year's sales easier to estimate")]),
    (("internet content",), [("Users and ads", "More users who stay longer see more ads, and ad prices rise and fall with the economy")]),
    (("internet retail",), [("Orders and cloud customers" , "More orders raise sales, and services sold to other businesses often keep more of each sale")]),
    (("drug", "biotechnology"), [("New drugs and trials", "An approval can add billions in sales, and a failed trial can take them away"), ("Patents", "When one runs out, cheaper copies take most of that drug's sales")]),
    (("medical", "diagnostics"), [("Hospital and lab spending", "Its customers buy more when budgets grow and patients come back")]),
    (("oil & gas midstream",), [("Volumes and contracts", "It's paid for what flows through its pipes, mostly under long contracts")]),
    (("oil & gas",), [("Oil and gas prices", "It can't set them, and they move its profit more than anything else"), ("Production", "How much it pumps, and what each barrel costs to get out")]),
    (("gold",), [("Gold price", "It can't set it, and it moves its profit more than anything else"), ("Production", "How much it mines, and what each ounce costs to get out")]),
    (("discount stores", "home improvement", "restaurants"), [("Sales at existing locations", "Growth from shops already open, called same-store sales, shows demand better than opening new ones")]),
    (("auto manufacturers",), [("Cars delivered and prices", "Price cuts sell more cars but leave less profit on each one")]),
    (("entertainment",), [("Subscribers and hits", "New members and popular shows raise sales, and making shows costs money up front")]),
    (("telecom",), [("Customers who stay", "Losing fewer customers each month, called low churn, keeps sales steady")]),
    (("credit services",), [("Card spending", "It earns a small fee each time people pay by card, so more spending means more profit")]),
    (("railroads",), [("Freight volumes and fuel", "More goods to move raise sales, and fuel is a large cost")]),
    (("aerospace", "farm & heavy", "industrial"), [("Orders waiting", "Orders not delivered yet, called the backlog, show sales to come")]),
    (("beverages", "household", "tobacco", "packaged"), [("Prices against units sold", "Raising prices helps until customers buy less or switch brands")]),
    (("chemicals",), [("Energy costs and contracts", "Energy is a large cost, and long contracts often pass it on to customers")]),
)


def own_lines(industry: str) -> list[tuple[str, str]]:
    name = industry.lower()
    return next((lines for words, lines in OWN if any(w in name for w in words)), [])


def profit_factors(industry: str, bank: bool, insurer: bool, health: bool) -> list[tuple[str, str]]:
    """(factor, why it matters) for the profit estimate, most important first."""
    if insurer:
        core = [("Premiums", "What customers pay for cover. More customers or higher prices raise it"),
                ("Claims", "What it pays out" + (" for its customers' care. When they see doctors more often, profit falls" if health else ". Storms and accidents can wipe out a year's profit")),
                ("Investment income", "It invests the premiums until claims come in, so interest rates matter")]
    elif bank:
        core = [("Loans and deposits", "It earns interest on what it lends, so more loans bring in more"),
                ("Interest margin", "The gap between the interest it earns and the interest it pays"),
                ("Credit losses", "Loans that won't be paid back. They rise in a recession"),
                ("Fees and trading", "Income from cards, advice and markets, which jumps around")]
    else:
        core = [("Sales", "Units sold × price. It's where profit starts"), *own_lines(industry),
                ("Costs and margins", "They decide how much of each sale is left as profit")]
    return [("What the company says", "Its own forecast, called guidance, is the starting point"), *core,
            ("Past results", "How fast it grew, and whether it usually beats or misses estimates"),
            ("Competitors", "A rival's better product or lower price takes sales away"),
            ("The economy", "Customers buy less in a slowdown" if not (bank or insurer) else "People borrow and spend less in a slowdown" if bank else "Fewer jobs and less spending mean fewer customers to insure"),
            *([] if bank or insurer else [("Interest rates and debt", "When rates rise, new debt costs more")]),
            ("Exchange rates", "Sales made in other countries are worth less when its home currency rises"),
            ("Rules, taxes and lawsuits", "A new law, tariff or fine can change costs quickly"),
            ("Management", "What leaders spend on, buy or cut shapes the next few years"),
            ("Number of shares", "Fewer shares means more profit for each one")]


def price_factors(bank: bool) -> list[tuple[str, str]]:
    """The same, for going from a profit estimate to a price target."""
    return [("P/E ratio", "Many multiply the EPS estimate by the P/E they think is fair, based on competitors and the stock's own past"),
            ("Book value and return on equity", "For banks, many also compare the price with what the owners' money earns") if bank else
            ("DCF", "Others add up all the cash they expect the company to make, in today's money"),
            ("Growth after next year", "Faster growth that lasts deserves a higher P/E"),
            ("Risk and interest rates", "Both raise the return buyers ask for, which lowers what a stock is worth today")]
