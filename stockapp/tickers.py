"""The stock list, each stock's comparison peers, and which index to judge it against.

The peers are in peers.json. Edit them freely: choosing good ones is a judgement call.
"""
import json
from pathlib import Path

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

# Same company, two listings: the prices differ because the currencies differ.
CROSS_LISTED = {
    "RY.TO": "RY", "TD.TO": "TD", "BNS.TO": "BNS", "BMO.TO": "BMO", "CM.TO": "CM",
    "SHOP.TO": "SHOP", "CNR.TO": "CNI", "CP.TO": "CP", "ENB.TO": "ENB", "TRP.TO": "TRP",
    "SU.TO": "SU", "CNQ.TO": "CNQ", "BCE.TO": "BCE", "ABX.TO": "B", "MFC.TO": "MFC",
}
CROSS_LISTED.update({us: ca for ca, us in list(CROSS_LISTED.items())})

# Two to four rivals for each company, most alike first, from annual reports and other company filings (December 2026). For each one:
# what they compete in ("in"), one sentence on why it's here, and whether the source names it. Each company also has its source,
# the companies we left out and why ("considered"), and what to watch out for ("note"). Share prices play no part.
RESEARCH = json.loads((Path(__file__).parent / "peers.json").read_text(encoding="utf-8"))
RESEARCH.update({us: RESEARCH[ca] for us, ca in CROSS_LISTED.items() if ca in RESEARCH and us not in RESEARCH})     # a US listing has the same rivals
PEERS = {t: [p["t"] for p in r["peers"]] for t, r in RESEARCH.items()}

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
