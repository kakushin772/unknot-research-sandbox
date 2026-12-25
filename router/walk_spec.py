"""Protocol for seeded, bounded, certified Reidemeister walks."""
from math import isfinite

LIMIT = 64
DELTA = {"R1+": 1, "R1-": -1, "R2+": 2, "R2-": -2, "R3": 0}
DEFAULT = {"steps": 4, "min_crossings": 0, "max_crossings": LIMIT, "attempts": 16,
           "weights": {"R1+": 2, "R1-": 3, "R2+": 4, "R2-": 4, "R3": 6}}


def options(raw=None):
    if raw is None:
        raw = {}
    if type(raw) is not dict or set(raw) - DEFAULT.keys():
        raise ValueError("Unknown walk parameters.")
    cfg = {**DEFAULT, **raw}
    for key, upper in (("steps", 32), ("min_crossings", LIMIT),
                       ("max_crossings", LIMIT), ("attempts", 48)):
        low = 0 if key == "min_crossings" else 1
        if type(cfg[key]) is not int or not low <= cfg[key] <= upper:
            raise ValueError(f"walk.{key} must be an integer in [{low}, {upper}].")
    if cfg["min_crossings"] > cfg["max_crossings"]:
        raise ValueError("walk.min_crossings exceeds max_crossings.")
    w = cfg["weights"]
    if (type(w) is not dict or set(w) - DELTA.keys() or
            any(type(x) not in (int, float) or not 0 <= x <= 10000 or not isfinite(x)
                for x in w.values()) or not any(w.values())):
        raise ValueError("Use finite weights from 0 to 10000 with at least one positive weight.")
    cfg["weights"] = {k: w[k] for k in DELTA if w.get(k)}
    return cfg


def advance(ids, next_id, survivors, n):
    if type(n) is not int or not 0 <= n <= LIMIT:
        raise ValueError("Invalid crossing count.")
    if len(survivors) != len(ids):
        raise ValueError("Bad survivor count.")
    updated = [None] * n
    for i, j in enumerate(survivors):
        if j is not None:
            if type(j) is not int or not 0 <= j < n or updated[j] is not None:
                raise ValueError("Invalid crossing lineage.")
            updated[j] = ids[i]
    for j in range(n):
        if updated[j] is None:
            updated[j] = next_id
            next_id += 1
    if not 0 <= next_id < 2**53:
        raise ValueError("Crossing ID space exhausted.")
    return updated, next_id
