"""Local JSON bridge. No user-provided scene text is evaluated."""
from pathlib import Path
import json
import sys

from layout import parse_pd, safe_layout
from moves import MAX_ROUTED_CROSSINGS


def example(n):
    if type(n) is not int:
        raise ValueError("Example must be an integer crossing count.")
    if n == 10 or (16 <= n <= MAX_ROUTED_CROSSINGS and n % 2 == 0):
        from spherogram import Link
        word = [1, -2] * (n // 2)
        if n % 6 == 0:
            word[-1] = 1
        return list(map(list, Link(braid_closure=word).PD_code()))
    if n not in (3, 5, 13) and not 17 <= n <= MAX_ROUTED_CROSSINGS:
        raise ValueError("Unknown example.")
    # Alternating two-strand braid closure. Number the arcs from 0 to 2n-1.
    return [[v % (2*n) for v in ((i+1, i+n+2, i+2, i+n+1) if i%2 == 0
                                   else (i+n+1, i+2, i+n+2, i+1))] for i in range(n)]


def route(source, action, value, settings=None, ids=None, next_id=None):
    if action not in ("example", "import", "redraw"):
        raise ValueError("Expected example, import or redraw.")
    if action == "redraw" and (type(value) is not int or not 0 <= value < 2**32):
        raise ValueError("Redraw seed must be an integer from 0 through 4294967295.")
    pd = example(value) if action == "example" else parse_pd(source)
    if len(pd) > MAX_ROUTED_CROSSINGS or any(x > 2**53-1 for row in pd for x in row):
        raise ValueError(f"Use at most {MAX_ROUTED_CROSSINGS} crossings and labels below 2^53.")
    if action == "redraw":
        from walk import redraw
        return redraw(pd, value, settings, ids, next_id)
    points, gap, anchors = safe_layout(pd)
    return dict(pd=pd, points=points, clearance=gap, anchors=anchors, seed=None,
                moves=[], certificate=[], attempt=0, row_ids=list(range(len(pd))), next_id=len(pd))


if __name__ == "__main__":
    try:
        path, action, value = sys.argv[1:]
        raw = Path(path).read_text(encoding="utf-8")
        if action == "redraw":
            req = json.loads(raw)
            result = route(json.dumps(req["pd"]), action, int(value), req["walk"], req["row_ids"], req["next_id"])
        else:
            result = route(raw, action, int(value))
        # Keep certificate integer fields intact across the Godot JSON bridge.
        result["certificate"] = json.dumps(result["certificate"], separators=(",", ":"))
    except ValueError as error:
        result = {"error": str(error)[:180]}
    except Exception as error:
        result = {"error": "Layout failed (" + type(error).__name__ + ")."}
    print(json.dumps(result, allow_nan=False))
