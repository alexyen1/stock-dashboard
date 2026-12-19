from build import crossed, side

assert side(100, 90, 110) == "inside" and side(80, 90, 110) == "below" and side(120, 90, 110) == "above"
assert crossed(None, "above") == "above"      # first run already past a level: alert once
assert crossed("above", "above") is None      # still above: no repeat
assert crossed("inside", "inside") is None
assert crossed("inside", "below") == "below"  # dropped back and crossed again: alert again
assert crossed("above", "below") == "below"
print("ok")
