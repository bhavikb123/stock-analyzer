"""The stock list, each stock's comparison peers, and which index to judge it against.

Edit the peers freely: choosing good ones is a judgement call.
"""

TOP_50 = [
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "BRK-B", "AVGO", "TSLA", "LLY",
    "JPM", "V", "WMT", "XOM", "UNH", "MA", "ORCL", "COST", "HD", "PG",
    "JNJ", "NFLX", "ABBV", "BAC", "KO", "CRM", "CVX", "MRK", "AMD", "PEP",
    "TMO", "ADBE", "CSCO", "LIN", "ACN", "MCD", "WFC", "ABT", "IBM", "PM",
    "GE", "QCOM", "TXN", "INTU", "CAT", "DIS", "VZ", "AMGN", "NOW", "GS",
]

NAMES = dict(zip(TOP_50, [
    "Apple", "Microsoft", "NVIDIA", "Alphabet (Google)", "Amazon",
    "Meta Platforms", "Berkshire Hathaway", "Broadcom", "Tesla", "Eli Lilly",
    "JPMorgan Chase", "Visa", "Walmart", "Exxon Mobil", "UnitedHealth",
    "Mastercard", "Oracle", "Costco", "Home Depot", "Procter & Gamble",
    "Johnson & Johnson", "Netflix", "AbbVie", "Bank of America", "Coca-Cola",
    "Salesforce", "Chevron", "Merck", "AMD", "PepsiCo",
    "Thermo Fisher", "Adobe", "Cisco", "Linde", "Accenture",
    "McDonald's", "Wells Fargo", "Abbott", "IBM", "Philip Morris",
    "GE Aerospace", "Qualcomm", "Texas Instruments", "Intuit", "Caterpillar",
    "Disney", "Verizon", "Amgen", "ServiceNow", "Goldman Sachs",
]))

# Two or three rivals for each company (Dec 2026), most alike first. Those that pass two of the four checks in peers.py
# go first. A third one with a single tick is there only if it's in the same business, and it counts for less.
# research/weights_study.py --peers lists every rival we looked at. Share prices play no part.
PEERS = {
    "AAPL": ["GOOGL", "MSFT"], "MSFT": ["GOOGL", "AMZN", "AAPL"], "NVDA": ["AVGO", "TSM", "AMD"],
    "GOOGL": ["META", "AAPL", "MSFT"], "AMZN": ["GOOGL", "MSFT", "COST"], "META": ["GOOGL", "AMZN"],
    "BRK-B": ["CB", "AIG", "PGR"], "AVGO": ["NVDA", "TSM", "AMD"], "TSLA": ["GM", "TM", "BYDDY"],
    "LLY": ["NVO", "JNJ", "ABBV"], "JPM": ["MS", "C", "BAC"], "V": ["MA", "AXP"],
    "WMT": ["TGT", "COST", "BJ"], "XOM": ["CVX", "SHEL", "TTE"], "UNH": ["ELV", "CVS", "CI"],
    "MA": ["V", "AXP"], "ORCL": ["SAP", "MSFT", "CRM"], "COST": ["BJ", "WMT", "TGT"],
    "HD": ["LOW", "FND"], "PG": ["UL", "CL", "KMB"], "JNJ": ["AZN", "MRK", "ABBV"],
    "NFLX": ["DIS", "SPOT"], "ABBV": ["AMGN", "MRK", "GILD"], "BAC": ["WFC", "C", "USB"],
    "KO": ["PEP", "MNST", "KDP"], "CRM": ["SAP", "INTU", "WDAY"], "CVX": ["SHEL", "XOM", "TTE"],
    "MRK": ["AMGN", "GILD", "ABBV"], "AMD": ["MRVL", "NVDA", "INTC"], "PEP": ["MDLZ", "KO", "KDP"],
    "TMO": ["DHR", "IQV", "A"], "ADBE": ["INTU", "CRM", "ADSK"], "CSCO": ["MSI", "ANET"],
    "LIN": ["APD", "ECL", "SHW"], "ACN": ["IBM", "CTSH", "INFY"], "MCD": ["YUM", "SBUX", "CMG"],
    "WFC": ["BAC", "C", "USB"], "ABT": ["MDT", "DHR", "SYK"], "IBM": ["ACN", "CTSH"],
    "PM": ["BTI", "MO"], "GE": ["RTX", "HWM"], "QCOM": ["AMD", "ADI", "TXN"],
    "TXN": ["ADI", "QCOM", "NXPI"], "INTU": ["ADBE", "ADP", "CRM"], "CAT": ["DE", "CMI", "PCAR"],
    "DIS": ["NFLX", "CMCSA"], "VZ": ["T", "TMUS"], "AMGN": ["MRK", "GILD", "BMY"],
    "NOW": ["WDAY", "CRM", "INTU"], "GS": ["MS", "JPM", "C"],
    # A few Canadian names, which you can type into the search box
    "RY.TO": ["TD.TO", "CM.TO", "BNS.TO"], "TD.TO": ["BNS.TO", "BMO.TO", "CM.TO"], "SHOP.TO": ["AMZN", "EBAY"],
    "CNR.TO": ["CP.TO", "CSX", "UNP"], "ENB.TO": ["OKE", "KMI", "WMB"], "BMO.TO": ["CM.TO", "BNS.TO", "TD.TO"],
    "BNS.TO": ["CM.TO", "BMO.TO", "TD.TO"], "CM.TO": ["BNS.TO", "BMO.TO", "TD.TO"], "CP.TO": ["CNR.TO", "CSX", "UNP"],
    "TRP.TO": ["WMB", "KMI", "ENB.TO"], "PPL.TO": ["KMI", "WMB", "OKE"], "SU.TO": ["CVE.TO", "IMO.TO", "CNQ.TO"],
    "CNQ.TO": ["COP", "EOG", "SU.TO"], "BCE.TO": ["RCI-B.TO", "T.TO", "QBR-B.TO"], "ABX.TO": ["NEM", "GFI", "AEM.TO"],
    "MFC.TO": ["GWO.TO", "SLF.TO", "PRU"],
}

# Direct rivals that Yahoo Finance files under different industries, and what they compete in. Judged by hand and kept short.
RIVALS = {frozenset(k.split()): v for k, v in {
    "AAPL GOOGL": "phones", "AAPL MSFT": "computers", "MSFT GOOGL": "cloud computing", "MSFT AMZN": "cloud computing",
    "GOOGL AMZN": "cloud computing", "META AMZN": "online ads", "AMZN WMT": "shopping", "AMZN COST": "shopping",
    "AMZN SHOP.TO": "online shopping", "EBAY SHOP.TO": "online selling", "ORCL SAP": "business software", "ORCL CRM": "business software", "CSCO ANET": "network equipment",
    "JPM MS": "investment banking", "JPM GS": "investment banking", "GS C": "investment banking", "BAC USB": "everyday banking", "WFC USB": "everyday banking",
    "BRK-B CB": "insurance", "BRK-B PGR": "insurance", "BRK-B TRV": "insurance", "DIS CMCSA": "films and theme parks", "NFLX SPOT": "streaming",
    "CNQ.TO SU.TO": "oil sands", "MFC.TO SLF.TO": "life insurance", "PEP MDLZ": "snacks", "ABT DHR": "medical tests", "CAT CMI": "engines",
}.items()}

# Same company, two listings: the prices differ because the currencies differ.
CROSS_LISTED = {
    "RY.TO": "RY", "TD.TO": "TD", "BNS.TO": "BNS", "BMO.TO": "BMO", "CM.TO": "CM",
    "SHOP.TO": "SHOP", "CNR.TO": "CNI", "CP.TO": "CP", "ENB.TO": "ENB", "TRP.TO": "TRP",
    "SU.TO": "SU", "CNQ.TO": "CNQ", "BCE.TO": "BCE", "ABX.TO": "B", "MFC.TO": "MFC",
}
CROSS_LISTED.update({us: ca for ca, us in list(CROSS_LISTED.items())})

# The US listing of a Canadian company has the same rivals.
PEERS.update({us: PEERS[ca] for us, ca in CROSS_LISTED.items() if ca in PEERS and us not in PEERS})
RIVALS.update({frozenset(CROSS_LISTED[t] if t.endswith(".TO") and t in CROSS_LISTED else t for t in k): v for k, v in list(RIVALS.items())})

# Wikipedia article for each company. Every title was opened and checked by hand: a guess can land on the wrong page.
WIKI = {
    "AAPL": "Apple Inc.", "MSFT": "Microsoft", "NVDA": "Nvidia", "GOOGL": "Alphabet Inc.", "GOOG": "Alphabet Inc.",
    "AMZN": "Amazon (company)", "META": "Meta Platforms", "BRK-B": "Berkshire Hathaway", "AVGO": "Broadcom",
    "TSLA": "Tesla, Inc.", "LLY": "Eli Lilly and Company", "JPM": "JPMorgan Chase", "V": "Visa Inc.", "WMT": "Walmart",
    "XOM": "ExxonMobil", "UNH": "UnitedHealth Group", "MA": "Mastercard", "ORCL": "Oracle Corporation", "COST": "Costco",
    "HD": "Home Depot", "PG": "Procter & Gamble", "JNJ": "Johnson & Johnson", "NFLX": "Netflix, Inc.", "ABBV": "AbbVie",
    "BAC": "Bank of America", "KO": "The Coca-Cola Company", "CRM": "Salesforce", "CVX": "Chevron Corporation",
    "MRK": "Merck & Co.", "AMD": "AMD", "PEP": "PepsiCo", "TMO": "Thermo Fisher Scientific", "ADBE": "Adobe Inc.",
    "CSCO": "Cisco", "LIN": "Linde plc", "ACN": "Accenture", "MCD": "McDonald's", "WFC": "Wells Fargo",
    "ABT": "Abbott Laboratories", "IBM": "IBM", "PM": "Philip Morris International", "GE": "GE Aerospace", "QCOM": "Qualcomm",
    "TXN": "Texas Instruments", "INTU": "Intuit", "CAT": "Caterpillar Inc.", "DIS": "The Walt Disney Company", "VZ": "Verizon",
    "AMGN": "Amgen", "NOW": "ServiceNow", "GS": "Goldman Sachs", "RY.TO": "Royal Bank of Canada",
    "TD.TO": "Toronto-Dominion Bank", "BNS.TO": "Scotiabank", "BMO.TO": "Bank of Montreal",
    "CM.TO": "Canadian Imperial Bank of Commerce", "SHOP.TO": "Shopify", "CNR.TO": "Canadian National Railway",
    "CP.TO": "Canadian Pacific Kansas City", "ENB.TO": "Enbridge", "TRP.TO": "TC Energy", "PPL.TO": "Pembina Pipeline",
    "SU.TO": "Suncor Energy", "CNQ.TO": "Canadian Natural Resources", "BCE.TO": "BCE Inc.", "ABX.TO": "Barrick Mining",
    "MFC.TO": "Manulife",
}
WIKI.update({us: WIKI[ca] for us, ca in CROSS_LISTED.items() if ca in WIKI and us not in WIKI})


def is_canadian(ticker: str) -> bool:
    return ticker.upper().endswith((".TO", ".V", ".NE"))


def benchmark_for(ticker: str) -> tuple[str, str]:
    """(ticker, name) of a fair index. Both are funds, so dividends are included."""
    if is_canadian(ticker):
        return "XIC.TO", "S&P/TSX Composite"
    return "SPY", "S&P 500"
