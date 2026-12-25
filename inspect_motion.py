"""Read-only continuous collision diagnostic for supplied synthetic tape IDs.

Edges i run from i to (i+1) % n. The model is straight centerlines with
linearly interpolated endpoints between stored samples, not the solver's
unobserved substeps or a finite-radius cable. Counts refer to edge-pair
events per interval. A boundary touch can appear in both neighboring ticks.
Each result names the ending frame and fraction t from the preceding one.
Only simple interior contacts count as crossings. Treat uncertain events as
requiring review. Swap entry and rollback can be discontinuous, so inspect
these separately. A Swap label alone does not authorize every intersection.
"""
import argparse
import json
from math import isfinite
import sys


MAX_DEPTH = 48


def sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def add(a, b):
    return a[0]+b[0], a[1]+b[1], a[2]+b[2]


def dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def cross(a, b):
    return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]


def vectors(points):
    a, b, c, d = points
    return sub(b, a), sub(d, c), sub(c, a)


def integers(points):
    # Binary samples are dyadic. A common denominator makes all signs exact,
    # including for nearly coplanar configurations and huge coordinate offsets.
    ratios = [[x.as_integer_ratio() for x in p] for p in points]
    scale = max(q for p in ratios for _, q in p)
    return tuple(tuple(n * (scale // q) for n, q in p) for p in ratios)


def contact(points):
    """Exact segment test at a known coplanar time."""
    u, v, w = vectors(points)
    n, s, r = cross(u, v), cross(w, v), cross(w, u)
    for k, det in enumerate(n):
        if det:
            a, b = s[k]*det, r[k]*det
            if min(a, b) < 0 or max(a, b) > det*det:
                return None
            return "endpoint" if a in (0, det*det) or b in (0, det*det) else "interior"
    if any(s) or any(r):
        return None
    # Collinear, possibly collapsed segments.
    a, b, c, d = points
    for i in range(3):
        if max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i]):
            return None
    return "collinear"


def product(a, b, c, d):
    """Quadratic Bernstein controls of lerp(a,b) x lerp(c,d), middle doubled."""
    return cross(a, c), add(cross(a, d), cross(b, c)), cross(b, d)


def sign(values):
    lo, hi = min(values), max(values)
    if lo >= 0:
        return int(hi > 0)
    if hi <= 0:
        return -1
    return None


def segment_bounds(n, s, r):
    # On a coplanar slice, A + u*AB = C + v*CD requires
    # S = u*N, R = v*N in every projection. Nonnegative Bernstein
    # controls with at least one positive prove strict positivity on (0,1).
    for axis in range(3):
        signs = []
        for numerator in (s, r):
            a = sign(tuple(v[axis] for v in numerator))
            b = sign(tuple(p[axis]-q[axis] for p, q in zip(n, numerator)))
            if a and b and a != b:
                return "outside"
            signs.extend((a, b))
        if all(signs):
            return "interior"
    return "unknown"


def variation(f):
    signs = [x > 0 for x in f if x]
    return sum(a != b for a, b in zip(signs, signs[1:]))


def root_time(f):
    """Approximate only the reported time, after the root is certified."""
    low, high = 0.0, 1.0
    for _ in range(36):
        a, b, c, d = f
        mid = a + 3*(b+c) + d
        t = (low + high) / 2
        if mid == 0:
            return t
        left = (8*a, 4*(a+b), 2*(a+2*b+c), mid)
        if variation(left):
            high, f = t, left
        else:
            low, f = t, (mid, 2*(b+2*c+d), 4*(c+d), 8*d)
    return (low + high) / 2


def separate(p, q):
    # An ordering of the entire two segments on one axis at both ends
    # persists throughout the interval by linearity.
    for k in range(3):
        a, b, c, d = (v[k] for v in p)
        e, f, g, h = (v[k] for v in q)
        if ((max(a, b) < min(c, d) and max(e, f) < min(g, h)) or
                (max(c, d) < min(a, b) and max(g, h) < min(e, f))):
            return True
    return False


def isolate(p, q, lo, hi, depth):
    """Return (fraction, kind) pairs. Only 'crossing' is a proven passage."""
    u, v, w = vectors(p)
    x, y, z = vectors(q)
    n = product(u, x, v, y)
    # F = (C-A) dot ((B-A) x (D-C)). Cubic Bernstein controls times 3.
    a, b, c = n
    f = (3*dot(w, a), dot(z, a)+dot(w, b), dot(w, c)+dot(z, b), 3*dot(z, c))
    coplanar = not any(f)
    results = []
    if depth == 0:
        for t, points, value in ((lo, p, f[0]), (hi, q, f[3])):
            if value == 0 and contact(points):
                if coplanar:
                    return [(t, "coplanar")]
                results.append((t, "sample_boundary"))
    # Descartes' rule in Bernstein form bounds roots in the OPEN interval.
    # Split points are handled explicitly once, not by either child.
    count = variation(f)
    if not count and not coplanar:
        return results
    bounds = segment_bounds(n, product(w, z, v, y), product(w, z, u, x))
    if bounds == "outside" or separate(p, q):
        return results
    mid = (lo+hi)/2
    if count == 1 and bounds == "interior":
        results.append((lo + (hi-lo)*root_time(f), "crossing"))
        return results
    if depth == MAX_DEPTH:
        results.append((mid, "unresolved"))
        return results

    m = tuple(map(add, p, q))  # twice the midpoint, keeping integers
    if f[0] + 3*(f[1]+f[2]) + f[3] == 0:
        hit = contact(m)
        if hit:
            if coplanar:
                return [(mid, "coplanar")]
            if hit == "interior":
                # F'(1/2) is proportional to f3+f2-f1-f0.
                hit = "crossing" if f[3]+f[2] != f[1]+f[0] else "multiple_root"
            results.append((mid, hit))
    left = isolate(tuple(map(add, p, p)), m, lo, mid, depth+1)
    if coplanar and left:
        return left  # one ambiguous report per permanently coplanar pair
    right = isolate(m, tuple(map(add, q, q)), mid, hi, depth+1)
    return results + left + right


def sweep(before, after):
    points = integers(before + after)
    return sorted(isolate(points[:4], points[4:], 0.0, 1.0, 0))


def candidates(p, q):
    """Sweep closed space-time AABBs along the wider horizontal axis."""
    n = len(p)
    x = int(max(a[1] for a in p)-min(a[1] for a in p) >
            max(a[0] for a in p)-min(a[0] for a in p))
    y = 1-x
    boxes = []
    for i, (a, c) in enumerate(zip(p, q)):
        j = (i+1) % n
        b, d = p[j], q[j]
        boxes.append((min(a[x], b[x], c[x], d[x]), max(a[x], b[x], c[x], d[x]),
                      min(a[y], b[y], c[y], d[y]), max(a[y], b[y], c[y], d[y]),
                      min(a[2], b[2], c[2], d[2]), max(a[2], b[2], c[2], d[2]), i))
    active = []
    for box in sorted(boxes):
        left, _, bottom, top, low, high, i = box
        active = [old for old in active if old[1] >= left]
        for _, _, y0, y1, z0, z1, j in active:
            if y0 > top or y1 < bottom or z0 > high or z1 < low or abs(i-j) in (1, n-1):
                continue
            yield (i, j) if i < j else (j, i)
        active.append(box)


def category(prev, current):
    # The guard samples after restoration. A cancelled in-flight Swap can
    # also restore a checkpoint without incrementing the guard counter.
    if (current["guard_rejections"] > prev["guard_rejections"] or
            (prev["swapping"] and not current["swapping"] and current["swaps"] == prev["swaps"])):
        return "rollback"
    if prev["swapping"]:
        return "swap_settle"
    if current["swapping"] or current["swaps"] > prev["swaps"]:
        return "swap_entry"
    return "ordinary"


def analyze(frames):
    result = {name: {"intervals": 0, "crossings": 0, "uncertain": 0,
                     "first_crossing": None, "first_uncertain": None}
              for name in ("ordinary", "swap_entry", "swap_settle", "rollback")}
    result["candidates"] = 0
    result["swap_entries_with_multiple_crossings"] = 0
    prev = None
    for current in frames:
        q = current["bodies"]
        if not all(isfinite(x) and isfinite(y) and isfinite(z) for x, y, z in q):
            raise ValueError(f"Non-finite position at frame {current['frame']}.")
        if prev is not None:
            p = prev["bodies"]
            n = len(p)
            mode = category(prev, current)
            stats = result[mode]
            stats["intervals"] += 1
            prior = stats["crossings"]
            for i, j in candidates(p, q):
                result["candidates"] += 1
                indices = i, (i+1) % n, j, (j+1) % n
                hits = sweep(tuple(p[k] for k in indices), tuple(q[k] for k in indices))
                for t, kind in hits:
                    exact = kind == "crossing"
                    stats["crossings" if exact else "uncertain"] += 1
                    field = "first_crossing" if exact else "first_uncertain"
                    old = stats[field]
                    if old is None or (old["frame"] == current["frame"] and old["t"] > t):
                        stats[field] = {"frame": current["frame"], "t": t, "edges": [i, j],
                                        "kind": kind, "held": [prev["held"], current["held"]]}
            if mode == "swap_entry" and stats["crossings"]-prior > 1:
                result["swap_entries_with_multiple_crossings"] += 1
        prev = current
    return result


def inspect(key):
    import recording
    meta = recording.metadata(key)
    # Consume the entire stream (including the final digest). Deliberately
    # bypass the native projection-agreement test so a bad sampled crossing
    # can be localized here too. Use recording.verify for the separate audit.
    result = analyze(recording._frames(meta, check_geometry=False))
    return {**{k: meta[k] for k in ("id", "source", "physics_mode", "frame_count", "body_count")},
            "swaps": meta["metrics"]["swaps"], **result}


def self_test():
    tests = 0

    def check(ok, name):
        nonlocal tests
        if not ok:
            raise AssertionError(name)
        tests += 1

    def pair(z, x=0):
        return ((-1, 0, 0), (1, 0, 0), (x, -1, z), (x, 1, z))

    a, b = pair(-1), pair(2)
    check(not sweep(pair(1, 2), pair(1)), "projection appears with clearance")
    check(not sweep(pair(-1, 2), pair(1, 2)), "coplanarity outside material segment")
    check(not sweep(pair(-1, 2), pair(3, 0)), "projected contact after depth order changes")
    check(not sweep(pair(1e-30), pair(2e-30)), "small positive gap")
    for order in ((0, 1, 2, 3), (1, 0, 2, 3), (2, 3, 1, 0)):
        events = sweep(tuple(a[i] for i in order), tuple(b[i] for i in order))
        check(len(events) == 1 and events[0][1] == "crossing" and
              abs(events[0][0] - 1/3) < 1e-10, "interior passage, edge reorder")
    check(abs(sweep(b, a)[0][0] - 2/3) < 1e-10, "reverse time")
    check(sweep(pair(-1, 1), pair(1, 1)) == [(0.5, "endpoint")], "endpoint contact")
    check(sweep(pair(0), b) == [(0.0, "sample_boundary")], "contact at frame zero")
    check(sweep(pair(0, -2), pair(0, 2)) == [(0.5, "coplanar")], "coplanar overlap")
    check(not sweep(pair(0, 2), pair(0, 3)), "coplanar disjoint")
    collinear = ((0, 0, 0), (1, 0, 0), (0.5, 0, 0), (2, 0, 0))
    check(sweep(collinear, collinear) == [(0.0, "coplanar")], "collinear overlap")

    # N=(s^2,-s,1). Offsetting C by (s,0,-s/16)/4 gives three
    # transverse passages. A constant offset can give two, or a tangency.
    def folded(s, x, z):
        c = (0.5+x, (s-1)/2, z-s/2)
        return ((0, 0, 0), (1, s, 0), c, add(c, (0, 1, s)))

    triple = sweep(folded(-0.5, -0.125, 1/128), folded(0.5, 0.125, -1/128))
    check(triple == [(t, "crossing") for t in (0.25, 0.5, 0.75)], "three cubic roots")
    double = sweep(folded(-0.5, 0.25, -1/64), folded(0.5, 0.25, -1/64))
    check(double == [(0.25, "crossing"), (0.75, "crossing")], "same order at endpoints")
    check(sweep(folded(-0.5, 0.25, 0), folded(0.5, 0.25, 0)) ==
          [(0.5, "multiple_root")], "tangency")
    check(sweep(folded(-1, 0.125, 0), folded(2, 0.125, 0))[0][1] == "unresolved",
          "non-dyadic double root stays uncertain")

    def frame(i, points, swap=False, count=0, rejected=0):
        return {"frame": i, "bodies": points, "held": -1, "swapping": swap,
                "swaps": count, "guard_rejections": rejected}

    p, q = a[1:] + a[:1], b[1:] + b[:1]
    pairs = set(candidates(p, q))
    check((1, 3) in pairs and (0, 3) not in pairs, "closing edge and seam adjacency")
    result = analyze([frame(0, p), frame(1, q), frame(2, p, True),
                      frame(3, q, count=1), frame(4, p, count=1, rejected=1)])
    for mode in ("ordinary", "swap_entry", "swap_settle", "rollback"):
        check(result[mode]["crossings"] == 1 and result[mode]["first_crossing"]["edges"] == [1, 3],
              f"separate {mode} interval")
    check(category(frame(0, p, True), frame(1, q)) == "rollback", "aborted Swap")
    print(json.dumps({"self_test": "passed", "checks": tests}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="run in-memory geometry cases only")
    parser.add_argument("ids", metavar="ID", nargs="*", help="explicit synthetic recording IDs")
    args = parser.parse_args()
    if args.self_test:
        if args.ids:
            parser.error("Do not combine --self-test with recording IDs.")
        self_test()
        return 0
    if not args.ids:
        parser.error("Provide one or more synthetic recording IDs or --self-test.")
    failed = False
    for key in args.ids:
        try:
            result = inspect(key)
        except (ValueError, OSError, KeyError, TypeError, OverflowError) as exc:
            result = {"id": key, "error": str(exc)}
            failed = True
        print(json.dumps(result, allow_nan=False), flush=True)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
