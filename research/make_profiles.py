"""Makes stockapp/profiles.json: what each listed company and peer does. Used when Yahoo refuses its company summary (stockapp/backup.py).

Run it from the project folder when the stock list or peers.json changes, on a computer Yahoo answers:  python -m research.make_profiles
It also compares the backup's share count and EBITDA with Yahoo's, and marks the companies where they differ.
"""
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from stockapp import backup, data
from stockapp.tickers import CROSS_LISTED, PEERS, TOP_50, WIKI

OUT = Path(backup.__file__).parent / "profiles.json"
# Listed shares per share in the accounts: Berkshire counts A shares, and one Toyota ADR is ten shares.
UNITS = {"BRK-B": 1500, "TM": .1, "SHEL": .5, "JAPAY": 2}
KEEP = ("name", "sector", "industry", "currency", "report_currency")


def profile(tk: str) -> tuple[str, dict | None]:
    c = data._summary(tk)
    if c is None or not c["industry"]:
        return tk, backup.PROFILES.get(tk)          # Yahoo didn't answer, so keep the old one
    p = {k: c[k] for k in KEEP} | ({"shares_x": UNITS[tk]} if tk in UNITS else {})
    backup.PROFILES[tk] = p
    try:
        b = backup.get_company(tk, data.get_fx)
    except Exception:  # noqa: BLE001
        b = None
    if b:
        if abs(c["shares"] / b["shares"] - 1) > .1:
            p["no_backup"] = True       # shares were just issued, or partners hold some that the accounts leave out
        if math.isfinite(c["ebitda"]) and math.isfinite(b["ebitda"]) and abs(b["ebitda"] / c["ebitda"] - 1) > .2:
            p["no_ebitda"] = True
    return tk, p


if __name__ == "__main__":
    names = sorted({*TOP_50, *CROSS_LISTED, *PEERS, *WIKI, *(p for v in PEERS.values() for p in v)})
    with ThreadPoolExecutor(5) as ex:
        got = {t: p for t, p in ex.map(profile, names) if p}
    OUT.write_text("{\n" + ",\n".join(f"  {json.dumps(t)}: {json.dumps(p, ensure_ascii=False)}" for t, p in got.items()) + "\n}\n", encoding="utf-8")
    print(len(got), "of", len(names), "| different share count:", {t: p["shares_x"] for t, p in got.items() if "shares_x" in p}, "| no backup:", [t for t, p in got.items() if "no_backup" in p], "| no EBITDA:", [t for t, p in got.items() if "no_ebitda" in p])
