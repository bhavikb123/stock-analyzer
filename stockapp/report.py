"""The one-page thesis: what the user wrote plus the tool's numbers, as a web page that prints to
one sheet, and as a small file that can be opened again later."""
from __future__ import annotations

import json
from html import escape

VIEWS = ["Worth more", "Fairly priced", "Worth less"]
VIEW_TEXT = dict(zip(VIEWS, ("worth more than its price", "about fairly priced", "worth less than its price")))
TEXT = ("claim", "business", "reason1", "reason2", "reason3", "cat1", "cat1_when", "cat2", "cat2_when",
        "risk1", "sign1", "risk2", "sign2", "risk3", "sign3", "wrong", "review")
MAX_TEXT = 1500
FORMAT = "stock-analyzer-thesis"


def parts_done(f: dict) -> dict[str, bool]:
    """The six things a reader looks for, and whether each one is written."""
    def has(*keys):
        return all(str(f.get(k) or "").strip() for k in keys)
    return {"A view and the main claim": f.get("view") in VIEWS and has("claim"),
            "What the company does": has("business"),
            "At least two reasons": sum(has(f"reason{k}") for k in (1, 2, 3)) >= 2,
            "A catalyst with a date": has("cat1", "cat1_when") or has("cat2", "cat2_when"),
            "At least two risks, each with an early sign": sum(has(f"risk{k}", f"sign{k}") for k in (1, 2, 3)) >= 2,
            "What would prove you wrong": has("wrong")}


def to_json(ticker: str, fields: dict, price: float, currency: str, day: str) -> str:
    return json.dumps({"format": FORMAT, "version": 1, "ticker": ticker, "saved": day, "price": price,
                       "currency": currency, "fields": {k: fields.get(k) for k in ("view", "owns", *TEXT)}}, indent=1)


def from_json(raw: bytes) -> dict:
    """Read a saved thesis. Anything unexpected is dropped, because a file can hold whatever someone puts in it."""
    try:
        d = json.loads(raw.decode("utf-8"))
        assert d["format"] == FORMAT and isinstance(d["fields"], dict)
        ticker, f = str(d["ticker"])[:15].upper(), d["fields"]
    except Exception:  # noqa: BLE001
        raise ValueError("That isn't a thesis saved from this tool.") from None
    out = {k: f[k][:MAX_TEXT] for k in TEXT if isinstance(f.get(k), str)}
    out["view"] = f.get("view") if f.get("view") in VIEWS else None
    out["owns"] = f.get("owns") is True
    price = d.get("price")
    good = isinstance(price, (int, float)) and not isinstance(price, bool) and 0 < price < 1e12
    return {"ticker": ticker, "saved": str(d.get("saved", ""))[:10], "price": float(price) if good else None, "fields": out}


CSS = """
@page { size: A4; margin: 13mm }
* { box-sizing: border-box }
body { font: 13px/1.45 Inter, "Segoe UI", Arial, sans-serif; color: #16202c; background: #fff; max-width: 190mm; margin: 0 auto; padding: 24px }
h1 { font-size: 25px; line-height: 1.2; margin: 0 }
h2 { font-size: 14px; margin: 17px 0 5px; color: #1a56b0; break-after: avoid }
p { margin: 0 0 6px; overflow-wrap: anywhere }
.sub, .foot { color: #5b6774 }
.claim { font-size: 17px; line-height: 1.4; margin: 14px 0 4px; font-weight: 600; overflow-wrap: anywhere }
.view { font-weight: 600 }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 0 28px }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums }
td, th { text-align: left; padding: 4px 8px 4px 0; border-bottom: 1px solid #e8ecf0; vertical-align: top; overflow-wrap: anywhere }
th { font-weight: 600; color: #5b6774 }
.num td:last-child { text-align: right; font-weight: 600; white-space: nowrap }
ol { margin: 0; padding-left: 20px } li { margin-bottom: 4px; overflow-wrap: anywhere }
.foot { font-size: 11px; margin-top: 16px; padding-top: 8px; border-top: 1px solid #e8ecf0 }
@media print { body { padding: 0; font-size: 11.5px } }
@media (max-width: 600px) { .cols { grid-template-columns: 1fr } }
"""


def html_page(name: str, ticker: str, day: str, f: dict, numbers: list[tuple[str, str]],
              values: list[tuple[str, str, str]], data_note: str) -> str:
    """`numbers` is (name, value). `values` is (case, value per share, against the price)."""
    def e(x):
        return escape(str(x or "").strip()).replace("\n", "<br>")

    def section(title, body):
        return f"<h2>{title}</h2>{body}" if body else ""
    reasons = "".join(f"<li>{e(f.get(f'reason{k}'))}</li>" for k in (1, 2, 3) if e(f.get(f"reason{k}")))
    cats = "".join(f"<tr><td>{e(f.get(f'cat{k}'))}</td><td>{e(f.get(f'cat{k}_when'))}</td></tr>" for k in (1, 2) if e(f.get(f"cat{k}")))
    risks = "".join(f"<tr><td>{e(f.get(f'risk{k}'))}</td><td>{e(f.get(f'sign{k}'))}</td></tr>" for k in (1, 2, 3) if e(f.get(f"risk{k}")))
    nums = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in numbers)
    vals = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td>{e(c)}</td></tr>" for a, b, c in values)
    own = f"The author owns {e(ticker)}." if f.get("owns") else f"The author does not own {e(ticker)}."
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{e(name)} thesis</title><style>{CSS}</style></head><body>"
            f"<h1>{e(name)}</h1><p class='sub'>{e(ticker)}, {e(day)}</p>"
            + (f"<p class='claim'>{e(f.get('claim'))}</p>" if e(f.get("claim")) else "")
            + (f"<p class='view'>My view: {VIEW_TEXT[f['view']]}</p>" if f.get("view") in VIEWS else "")
            + section("The company", f"<p>{e(f.get('business'))}</p>" if e(f.get("business")) else "")
            + section("Why", f"<ol>{reasons}</ol>" if reasons else "")
            + "<div class='cols'><div>" + section("Key numbers", f"<table class='num'>{nums}</table>" if nums else "") + "</div><div>"
            + section("What it could be worth", f"<table><tr><th>Case</th><th>Per share</th><th>Against price</th></tr>{vals}</table>" if vals else "")
            + section("What could change minds", f"<table><tr><th>Event</th><th>When</th></tr>{cats}</table>" if cats else "")
            + "</div></div>"
            + section("What could go wrong", f"<table><tr><th>Risk</th><th>First sign of it</th></tr>{risks}</table>" if risks else "")
            + section("What would prove me wrong", f"<p>{e(f.get('wrong'))}</p>" if e(f.get("wrong")) else "")
            + (f"<p class='sub'>I'll check this again: {e(f.get('review'))}</p>" if e(f.get("review")) else "")
            + f"<p class='foot'>{own} Written for learning. This is the author's opinion and not advice for anyone else. {e(data_note)}</p></body></html>")
