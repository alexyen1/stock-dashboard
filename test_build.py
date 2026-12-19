from build import crossed, side

assert side(100, 90, 110) == "inside" and side(80, 90, 110) == "below" and side(120, 90, 110) == "above"
assert crossed(None, "above") == "above"      # first run already past a level: alert once
assert crossed("above", "above") is None      # still above: no repeat
assert crossed("inside", "inside") is None
assert crossed("inside", "below") == "below"  # dropped back and crossed again: alert again
assert crossed("above", "below") == "below"
print("ok")

from manage_tickers import add, crossings, remove, suggest, symbols

# Fixed sample, not the real config.yml: the real one changes whenever a stock is added from the page.
cfg = """# Edit freely.
tickers:
  - {symbol: COST, name: Costco,          below: 1000, above: 1115, about: "Costco."}
  - {symbol: NVDA, name: NVIDIA,          below: 115,  above: 175}
"""
added = add(cfg, {"symbol": "AAPL", "name": "Apple: Inc", "below": 200, "above": 260.5, "about": 'Makes "iPhones".'})
assert symbols(added)[-1] == "AAPL" and added.startswith(cfg)
assert added.endswith('{symbol: "AAPL", name: "Apple: Inc", below: 200, above: 260.5, about: "Makes \\"iPhones\\"."}\n')
assert symbols(remove(added, "AAPL")) == symbols(cfg)
assert "NVDA" not in symbols(remove(cfg, "NVDA")) and "# Edit freely" in remove(cfg, "NVDA")
for bad in [lambda: add(cfg, {"symbol": "COST"}), lambda: remove(cfg, "ZZZ"),
            lambda: add(cfg, {"symbol": "A", "below": 300, "above": 200})]:
    try:
        bad()
        raise AssertionError("should have refused")
    except ValueError:
        pass

from manage_tickers import from_pct
assert from_pct(141.22, "10", -1) == 127 and from_pct(141.22, "10", 1) == 155  # rounded to $1 steps
assert from_pct(3.17, 10, -1) == 2.86  # cheap stocks get cent steps
assert from_pct(1041.02, 5, -1) == 990 and from_pct(1041.02, "", 1) is None
for bad in ["0", "100", "-5", "abc"]:
    try:
        from_pct(100, bad, -1)
        raise AssertionError(bad)
    except ValueError:
        pass
assert crossings([1, 3, 1, 3], 2) == 3 and crossings([1, 2, 3], 2) == 1 and crossings([1, 1.5], 2) == 0
closes = [100 + 10 * (i % 2) for i in range(250)] + [105]  # bounces 100<->110 daily, ends at 105
below, above = suggest(closes)
assert below < 100 and above > 110, (below, above)  # skips the busy 100-110 band
assert crossings(closes, below) <= 6 and crossings(closes, above) <= 6
print("ok")
