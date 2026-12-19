"""Add or remove a ticker in config.yml. Run by the 'tickers' workflow, which the add-stock Worker starts.

Inputs come from env: ACTION (add/remove), SYMBOL, and optional NAME, BELOW, ABOVE.
Prints one 'RESULT: ...' line, which the Worker shows on the page; exits 1 if nothing changed.
"""
import json
import math
import os
import pathlib
import re
import sys

import yaml

CONFIG = pathlib.Path(__file__).parent / "config.yml"
SYMBOL = re.compile(r"^[A-Z0-9.^=-]{1,15}$")
MAX_CROSSINGS = 6  # a level crossed at most ~3 round trips in the past year, so alerts stay rare
MIN_GAP = 0.04     # and at least 4% (or a typical month's move, if bigger) from today's price


def level(v):
    if v in (None, ""):
        return None
    v = float(v)
    if not v > 0:
        raise ValueError("alert levels must be positive numbers")
    return int(v) if v == int(v) else v


def symbols(text):
    return [str(t["symbol"]) for t in yaml.safe_load(text)["tickers"]]


def crossings(closes, lvl):
    sides = [c > lvl for c in closes if c != lvl]
    return sum(a != b for a, b in zip(sides, sides[1:]))


def suggest(closes):
    """Round-number levels below and above the last close that a year of closes rarely crossed."""
    price = closes[-1]
    rets = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    mean = sum(rets) / len(rets)
    gap = max(MIN_GAP, math.sqrt(21 * sum((r - mean) ** 2 for r in rets) / len(rets)))  # 1-month 1σ move
    raw = price * 0.005
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    # Walk outward from just past the gap; a level beyond the year's range has 0 crossings, so both loops end.
    below = math.floor(price * (1 - gap) / step) * step
    while crossings(closes, below) > MAX_CROSSINGS:
        below -= step
    above = math.ceil(price * (1 + gap) / step) * step
    while crossings(closes, above) > MAX_CROSSINGS:
        above += step
    return level(round(below, 6)), level(round(above, 6))


def short_name(info, sym):
    name = info.get("longName") or info.get("shortName") or sym  # shortName is cut at 31 characters
    suffix = re.compile(r",?\s+(Inc|Corp|Corporation|Company|Co|Ltd|Limited|plc|N\.?V|S\.?A|AG|SE|Holdings?)\.?$", re.I)
    while suffix.search(name):
        name = suffix.sub("", name)
    return name[:60]


def about(info):
    """First sentence of Yahoo's business summary, as a one-line explainer."""
    text = (info.get("longBusinessSummary") or "").strip()
    first = re.split(r"(?<=[a-z0-9)]\.)\s+(?=[A-Z])", text)[0].replace(", together with its subsidiaries,", "")
    return first if len(first) <= 140 else first[:137].rsplit(" ", 1)[0].rstrip(",;") + "…"


def remove(text, sym):
    if sym not in symbols(text):
        raise ValueError(f"{sym} isn't on the dashboard")
    line = re.compile(rf'\s*- \{{symbol: "?{re.escape(sym)}"?,')
    out = "".join(l for l in text.splitlines(keepends=True) if not line.match(l))
    if sym in symbols(out):
        raise ValueError(f"couldn't find {sym}'s line in config.yml; edit it by hand")
    return out


def add(text, entry):
    """Append one ticker line, keeping the file's comments and layout."""
    if entry["symbol"] in symbols(text):
        raise ValueError(f"{entry['symbol']} is already on the dashboard")
    if entry.get("below") is not None and entry.get("above") is not None and entry["below"] >= entry["above"]:
        raise ValueError("the 'falls below' level must be lower than the 'rises above' level")
    # JSON strings/numbers are valid YAML, so odd characters in a name can't break the file.
    line = "  - {" + ", ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in entry.items() if v not in (None, "")) + "}\n"
    return (text if text.endswith("\n") else text + "\n") + line


def lookup(sym):
    """Name, one-line explainer and a year of closes from Yahoo. Raises if the symbol has no prices."""
    import yfinance as yf

    t = yf.Ticker(sym)
    closes = [float(c) for c in t.history(period="1y")["Close"].dropna()]
    if len(closes) < 20:
        raise ValueError(f"no price history found for {sym}; check the symbol")
    try:
        info = t.info or {}
    except Exception:  # name/explainer are nice-to-have; prices are what matter
        info = {}
    return short_name(info, sym), about(info), closes


def main():
    action, sym = os.environ["ACTION"].strip().lower(), os.environ["SYMBOL"].strip().upper()
    try:
        if not SYMBOL.match(sym):
            raise ValueError(f"'{sym}' doesn't look like a stock symbol")
        text = CONFIG.read_text()
        if action == "remove":
            CONFIG.write_text(remove(text, sym))
            print(f"RESULT: Stopped tracking {sym}.")
            return
        if action != "add":
            raise ValueError("action must be add or remove")
        if sym in symbols(text):
            raise ValueError(f"{sym} is already on the dashboard")
        name, explainer, closes = lookup(sym)
        below, above = level(os.environ.get("BELOW")), level(os.environ.get("ABOVE"))
        sb, sa = suggest(closes)
        entry = {"symbol": sym, "name": (os.environ.get("NAME") or "").strip()[:60] or name,
                 "below": sb if below is None else below, "above": sa if above is None else above, "about": explainer}
        CONFIG.write_text(add(text, entry))
    except Exception as e:
        print(f"RESULT: Nothing changed: {e}")
        sys.exit(1)
    print(f"RESULT: Added {entry['name']} ({sym}), alerts below ${entry['below']:,} and above ${entry['above']:,}.")


if __name__ == "__main__":
    main()
