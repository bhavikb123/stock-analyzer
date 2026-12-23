"""The stock list, each stock's comparison peers, and which index to judge it against.

Peers are hand-picked competitors. Edit them freely: choosing good peers is a judgement call.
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

PEERS = {
    "AAPL": ["MSFT", "GOOGL", "DELL", "HPQ"], "MSFT": ["GOOGL", "AMZN", "ORCL", "CRM"],
    "NVDA": ["AMD", "AVGO", "QCOM", "INTC"], "GOOGL": ["META", "MSFT", "AMZN", "PINS"],
    "AMZN": ["WMT", "COST", "MSFT", "GOOGL"], "META": ["GOOGL", "PINS", "SNAP", "NFLX"],
    "BRK-B": ["PGR", "CB", "TRV", "AIG"], "AVGO": ["NVDA", "QCOM", "TXN", "MRVL"],
    "TSLA": ["GM", "F", "TM", "RIVN"], "LLY": ["NVO", "MRK", "ABBV", "PFE"],
    "JPM": ["BAC", "WFC", "C", "GS"], "V": ["MA", "AXP", "PYPL", "FISV"],
    "WMT": ["COST", "TGT", "KR", "AMZN"], "XOM": ["CVX", "COP", "SHEL", "BP"],
    "UNH": ["ELV", "CI", "CVS", "HUM"], "MA": ["V", "AXP", "PYPL", "FISV"],
    "ORCL": ["MSFT", "SAP", "CRM", "NOW"], "COST": ["WMT", "TGT", "BJ", "KR"],
    "HD": ["LOW", "FND", "TSCO", "WMT"], "PG": ["CL", "KMB", "UL", "CHD"],
    "JNJ": ["PFE", "MRK", "ABT", "MDT"], "NFLX": ["DIS", "WBD", "ROKU", "SPOT"],
    "ABBV": ["BMY", "AMGN", "MRK", "PFE"], "BAC": ["JPM", "WFC", "C", "USB"],
    "KO": ["PEP", "KDP", "MNST", "KHC"], "CRM": ["ADBE", "NOW", "ORCL", "MSFT"],
    "CVX": ["XOM", "COP", "SHEL", "BP"], "MRK": ["PFE", "BMY", "LLY", "ABBV"],
    "AMD": ["NVDA", "INTC", "QCOM", "AVGO"], "PEP": ["KO", "KDP", "MDLZ", "GIS"],
    "TMO": ["DHR", "A", "IQV", "WAT"], "ADBE": ["CRM", "INTU", "NOW", "ADSK"],
    "CSCO": ["ANET", "HPE", "MSI", "NOK"], "LIN": ["APD", "ECL", "SHW", "DD"],
    "ACN": ["IBM", "CTSH", "INFY", "EPAM"], "MCD": ["YUM", "SBUX", "CMG", "QSR"],
    "WFC": ["JPM", "BAC", "C", "USB"], "ABT": ["MDT", "SYK", "BSX", "JNJ"],
    "IBM": ["ACN", "ORCL", "HPE", "CTSH"], "PM": ["MO", "BTI", "KO", "PG"],
    "GE": ["RTX", "HON", "SAFRY", "HWM"], "QCOM": ["AVGO", "TXN", "AMD", "NXPI"],
    "TXN": ["ADI", "NXPI", "MCHP", "ON"], "INTU": ["ADBE", "ADP", "PAYX", "CRM"],
    "CAT": ["DE", "CMI", "PCAR", "AGCO"], "DIS": ["NFLX", "WBD", "CMCSA", "SONY"],
    "VZ": ["T", "TMUS", "CMCSA", "CHTR"], "AMGN": ["GILD", "BIIB", "REGN", "ABBV"],
    "NOW": ["CRM", "ADBE", "WDAY", "ORCL"], "GS": ["MS", "JPM", "SCHW", "C"],
    # A few Canadian names, which you can type into the search box
    "RY.TO": ["TD.TO", "BNS.TO", "BMO.TO", "CM.TO"], "TD.TO": ["RY.TO", "BNS.TO", "BMO.TO", "CM.TO"],
    "SHOP.TO": ["WIX", "GDDY", "XYZ", "AMZN"], "CNR.TO": ["CP.TO", "UNP", "CSX", "NSC"],
    "ENB.TO": ["TRP.TO", "PPL.TO", "KMI", "WMB"],
}

# Same company, two listings: the prices differ because the currencies differ.
CROSS_LISTED = {
    "RY.TO": "RY", "TD.TO": "TD", "BNS.TO": "BNS", "BMO.TO": "BMO", "CM.TO": "CM",
    "SHOP.TO": "SHOP", "CNR.TO": "CNI", "CP.TO": "CP", "ENB.TO": "ENB", "TRP.TO": "TRP",
    "SU.TO": "SU", "CNQ.TO": "CNQ", "BCE.TO": "BCE", "ABX.TO": "B", "MFC.TO": "MFC",
}
CROSS_LISTED.update({us: ca for ca, us in list(CROSS_LISTED.items())})


def is_canadian(ticker: str) -> bool:
    return ticker.upper().endswith((".TO", ".V", ".NE"))


def benchmark_for(ticker: str) -> tuple[str, str]:
    """(ticker, name) of a fair index. Both are funds, so dividends are included."""
    if is_canadian(ticker):
        return "XIC.TO", "S&P/TSX Composite"
    return "SPY", "S&P 500"
