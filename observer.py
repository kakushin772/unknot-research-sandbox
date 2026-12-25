"""Read-only checks on experiment snapshots. No engine, router or policy imports.

A trace contains action boundaries, not every physics tick. Native replay is
still needed to check the intervening motion, dwell time and reported inputs.
"""
from collections import defaultdict
from math import dist, isfinite
from typing import NamedTuple


# Godot solves the 2D intersection with float32 vectors. Recompute in double.
EPS = 0.0005


class Hit(NamedTuple):
    a: float
    b: float
    gap: float
    turn: int
    xy: tuple


def _check(condition, detail):
    if not condition:
        raise ValueError(detail)


def _number(x):
    _check(type(x) in (int, float) and isfinite(x), "expected finite number")
    return x


def _index(x):
    # Godot decodes JSON integers as doubles.
    _check(0 <= _number(x) <= 2**53 - 1 and x == int(x), "invalid index or counter")
    return int(x)


def _array(value, length=None):
    _check(isinstance(value, list) and (length is None or len(value) == length),
           "invalid array or length")
    return value


def _project(points):
    """Solve for intersections of non-neighboring half-open edges on a ring."""
    edges = list(zip(points, points[1:] + points[:1]))
    # Sweep independently of the engine. Keep the smaller material index
    # first so the winding, height and half-open endpoint tests are unchanged.
    boxes = sorted((min(a[0], b[0]), max(a[0], b[0]), index)
                   for index, (a, b) in enumerate(edges))
    active = []
    for left, right, k in boxes:
        active = [(hi, idx) for hi, idx in active if hi >= left]
        for _, other in active:
            i, j = (other, k) if other < k else (k, other)
            if j - i == 1 or j - i == len(edges) - 1:
                continue
            (x, y, z), (ex, ey, ez) = edges[i]
            (u, v, w), (eu, ev, ew) = edges[j]
            if max(v, ev) < min(y, ey) or min(v, ev) > max(y, ey):
                continue
            dx, dy = ex - x, ey - y
            du, dv = eu - u, ev - v
            det = dx * dv - dy * du
            if abs(det) < 1e-5:
                continue
            t = ((u - x) * dv - (v - y) * du) / det
            s = ((u - x) * dy - (v - y) * dx) / det
            if 0 <= t < 1 and 0 <= s < 1:
                gap = z + t * (ez - z) - w - s * (ew - w)
                yield Hit(i + t, j + s, gap, 1 if det > 0 else -1, (x + t*dx, y + t*dy))
        active.append((right, k))


def _observe(state, n, swaps, params, gameplay, strict):
    points = _array(state["bodies"], n)
    for point in points:
        for coordinate in _array(point, 3):
            _number(coordinate)
    if strict:
        _check(all(0 < dist(points[i-1], point) < params["guard_max_link"] + EPS
                   for i, point in enumerate(points)), "broken or collapsed link")
    _check(_index(state["swaps"]) == swaps, "wrong swap count")
    claims = _array(state["crossings"])
    measured = sorted(_project(points))
    _check(len(measured) == len(claims), "wrong crossing count")
    hits = {}
    ordered = sorted(claims, key=lambda c: (_number(c["a"]), _number(c["b"])))
    for h, claim in zip(measured, ordered):
        key = _index(claim["id"])
        _check(key not in hits and 0 <= claim["a"] < claim["b"] < n, "bad crossing identity")
        _check(_number(claim["turn"]) == h.turn and
               (not strict or abs(h.gap) >= params["guard_gap"] - EPS) and
               all(abs(_number(claim[k]) - getattr(h, k)) <= EPS for k in ("a", "b", "gap")),
               f"crossing {key} disagrees with geometry")
        hits[key] = h
    clear = _index(state["clear_ticks"])
    _check(not hits or clear == 0, "clear counter with crossings")
    if gameplay and clear:
        _check(all(abs(p[2] - params["clear_center_z"]) <= params["clear_tolerance"] for p in points),
               "Gameplay completion above the floor")
    return hits, clear


def _distance(a, b, n):
    return min(abs(a-b), n - abs(a-b))


def _initial(pd, anchors, hits, n):
    """Follow label pairs from port 0 of row 0 in the submitted cyclic order."""
    count = len(_array(pd))
    if count == 0:
        _check(not hits and anchors == [], "empty circle has crossings")
        return
    _check(1 <= count <= 64 and set(hits) == set(range(count)), "initial PD row IDs")
    _array(anchors, count)
    ends = defaultdict(list)
    visits, marks = [], []
    for row, ports in enumerate(pd):
        for port, label in enumerate(_array(ports, 4)):
            ends[_index(label)].append((row, port))
        hit = hits[row]
        _check(abs(hit.gap) >= 0.5 - EPS, "initial crossing lacks depth")
        under, over = (hit.a, hit.b) if hit.gap < 0 else (hit.b, hit.a)
        for side, mark in enumerate(_array(anchors[row], 2)):
            t = (under, over)[side]
            _check(_index(mark) < n and _distance(t, mark, n) <= 2.2 + EPS,
                   f"row {row} misplaced or reversed anchor")
            marks.append((mark, (row, side)))
            visits.append((t, (row, side)))
    _check(all(len(pair) == 2 for pair in ends.values()), "invalid PD edge multiplicity")
    incoming = {}
    row, port = 0, 0
    for _ in range(2 * count):
        key = row, port % 2
        _check(key not in incoming, "PD does not describe a single component")
        incoming[key] = port
        out = (port + 2) % 4
        first, second = ends[pd[row][out]]
        row, port = second if first == (row, out) else first
    _check((row, port) == (0, 0), "open PD")
    for samples in (marks, visits):
        order = [key for _, key in sorted(samples)]
        start = order.index((0, 0))
        _check(len({t for t, _ in samples}) == len(order) and
               order[start:] + order[:start] == list(incoming), "PD traversal mismatch")
    for row, hit in hits.items():
        rotation = (incoming[row, 1] - incoming[row, 0]) % 4
        _check((rotation == 1) == (hit.gap * hit.turn < 0), f"PD rotation at row {row}")


def _swap(before, after, target, n):
    _check(target in before and before.keys() == after.keys(), "invalid swap target or IDs")
    for key, old in before.items():
        new = after[key]
        # When a strand moves over the closing joint, a and b exchange
        # roles, negating both the determinant and the signed height.
        candidates = []
        for other, h in after.items():
            if dist(old.xy, h.xy) > 2 + EPS:
                continue
            for a, b, sign in ((h.a, h.b, 1), (h.b, h.a, -1)):
                if max(_distance(old.a, a, n), _distance(old.b, b, n)) <= 2.2 + EPS:
                    candidates.append((other, sign))
        _check(candidates == [(key, old.turn * new.turn)], "nonlocal or ambiguous swap")
        _check(min(abs(old.gap), abs(new.gap)) >= 0.5 - EPS, "swap lacks depth")
        flipped = old.turn * old.gap * new.turn * new.gap < 0
        _check(flipped == (key == target), f"unexpected depth change at crossing {key}")


def _audit(trace, require_profile):
    config = trace["config"]
    if require_profile or "physics_profile" in trace or {"physics_mode", "physics_overrides"}.intersection(config):
        from profiles import validate_config, validation_level
        profile = validate_config(trace.get("physics_profile"), config)
        params, gameplay = profile["parameters"], profile["mode"] == "gameplay"
        strict = validation_level(profile) == "strict"
    else:
        # Historical, unprofiled observations use the original research guards.
        params = {"guard_max_link": 1.65, "guard_gap": 0.25, "clear_ticks": 30}
        gameplay = False
        strict = True
    actions = _array(config["actions"])
    steps = _array(trace["steps"], len(actions))
    previous = trace["initial"]
    n = len(_array(previous["bodies"]))
    _check(4 <= n <= 1280, "invalid body count")
    swaps = ticks = 0
    # Frame zero was admitted by the same signed PD and geometry checks in both modes.
    before, clear = _observe(previous, n, swaps, params, gameplay, strict=True)
    ids = trace.get("row_ids", list(range(len(trace["pd"]))))
    _check(len(ids) == len(before) and set(ids) == set(before), "wrong persistent crossing IDs")
    _initial(trace["pd"], trace["anchors"], {i: before[key] for i, key in enumerate(ids)}, n)
    highest = max(max(before, default=-1), _index(trace.get("next_id", 0)) - 1)
    for i, (action, step) in enumerate(zip(actions, steps)):
        try:
            ok, elapsed = step["ok"], _index(step["ticks"])
            _check(type(ok) is bool and isinstance(step["reason"], str), "missing action result")
            op = action["op"]
            _check(op in ("swap", "drag", "wait") and action == step["action"], "wrong action")
            if op == "swap":
                target = _index(action["id"])
                swaps += int(ok)
            else:
                duration = _index(action["ticks"])
                _check(0 < duration and (not ok or elapsed >= duration), "action duration")
                if op == "drag":
                    _check(_index(action["body"]) < n or not ok, "unknown drag body")
                    for delta in _array(action["delta"], 2):
                        _number(delta)
            _check(not ok or elapsed > 0, "zero-tick success")
            ticks += elapsed
            state = step["state"]
            after, dwell = _observe(state, n, swaps, params, gameplay, strict)
            _check(dwell <= clear + elapsed, "impossible clear counter")
            if strict:
                _check(all(k > highest for k in after.keys() - before.keys()), "reused crossing ID")
                if ok and op == "swap":
                    _swap(before, after, target, n)
                else:
                    if not ok:
                        _check(before.keys() == after.keys() and
                               all(dist(p, q) <= 0.05 for p, q in zip(previous["bodies"], state["bodies"])),
                               "rejected action was not rolled back")
                    for key in before.keys() & after.keys():
                        old, new = before[key], after[key]
                        _check(old.turn * old.gap * new.turn * new.gap > 0,
                               f"unrequested depth change at crossing {key}")
                highest = max(highest, max(after, default=-1))
            previous, before, clear = state, after, dwell
        except ValueError as exc:
            raise ValueError(f"step {i}: {exc}") from exc
    metrics = trace["metrics"]
    passed = not before and clear >= params["clear_ticks"]
    _check(_index(metrics["steps"]) == len(steps) and _index(metrics["swaps"]) == swaps
           and _index(metrics["ticks"]) == ticks and
           metrics["completed"] is passed, "wrong metrics")


def validate(trace: dict, *, require_profile=False) -> None:
    """Check observations and counts. Enforce protected transitions only with guards enabled."""
    try:
        _audit(trace, require_profile)
    except (KeyError, TypeError, IndexError, OverflowError, AttributeError) as exc:
        raise ValueError(f"malformed trace ({type(exc).__name__})") from exc
