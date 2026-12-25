"""Explicit Spherogram 2.4.1 operations with independent signed certificates."""
from itertools import permutations
from random import Random

from spherogram.links import simplify
from spherogram import Link
from spherogram.links.links_base import CrossingStrand

from certificate import verify_step
from layout import safe_layout
from moves import read_link, signature
from walk_spec import DELTA, advance, options


def key(cs):
    return cs.crossing.label, cs.strand_index


def locations(link, move):
    if not link.crossings:
        return {"R1+": [("left",), ("right",)], "R2+": [()]}.get(move, [])
    if move == "R1+":
        return [(key(c), hand) for c in link.crossing_strands() for hand in ("left", "right")]
    if move == "R2+":
        return [tuple(map(key, pair)) for face in link.faces() for pair in permutations(face, 2)]
    if move == "R3":
        # Keep Spherogram's order inside each eligible triangle.
        return [tuple(map(key, triple)) for triple in simplify.possible_type_III_moves(link)]
    size = -DELTA[move]
    sites = []
    for face in link.faces():
        if len(face) != size:
            continue
        rows = tuple(cs.crossing.label for cs in face)
        if size == 1:
            sites.append(rows)
        elif rows[0] != rows[1] and face[0].strand_index % 2 != face[1].strand_index % 2:
            sites.extend((rows, rows[::-1]))
    return sites


def _apply(base, move, site):
    """Return a single exact local move. Never run automatic simplification."""
    if move not in DELTA or (not base.crossings and move not in ("R1+", "R2+")):
        raise ValueError("Invalid move family for this diagram.")
    if not base.crossings:
        # Spherogram represents a crossing-free component with no strands.
        # Subdivide the circle solely to supply handles to its move API.
        link = Link([])
        first, second = simplify.Strand(), simplify.Strand()
        c = CrossingStrand(first, 0)
        if move == "R1+":
            first[0] = first[1]
            simplify.reverse_type_I(link, c, 0, site[0])
            built = Link(link.crossings + [first])
        else:
            first[0], first[1] = second[1], second[0]
            simplify.reverse_type_II(link, c, c.next_corner(), 0, 1)
            built = Link(link.crossings + [first, second])
        return built, []
    link = base.copy()
    n = len(link.crossings)
    def edge(pair):
        row, port = pair
        return CrossingStrand(link.crossings[row], port)
    if move == "R1+":
        simplify.reverse_type_I(link, edge(site[0]), n, site[1])
    elif move == "R2+":
        simplify.reverse_type_II(link, edge(site[0]), edge(site[1]), n, n+1)
    elif move == "R3":
        simplify.reidemeister_III(link, [edge(p) for p in site])
    else:
        remove = simplify.reidemeister_I if move == "R1-" else simplify.reidemeister_I_and_II
        if move == "R2-" and n == 2:
            # The API tries RI first. Subdividing the exterior self-loops
            # leaves the removable bigon intact and avoids a partial RI.
            for crossing in link.crossings:
                for port, (neighbor, _) in enumerate(crossing.adjacent):
                    if neighbor is crossing:
                        simplify.insert_strand(crossing, port)
                        break
        eliminated, _ = remove(link, link.crossings[site[0]])
        # The upstream RII routine may prefer a different bigon or an RI.
        if {c.label for c in eliminated} != set(site):
            return None
    if len(link.crossings) != n + DELTA[move]:
        return None
    if not link.crossings:
        return (link, [None]*n) if link.unlinked_unknot_components == 1 else None
    link._rebuild(same_components_and_orientations=True)
    if len(link.link_components) != 1 or link.unlinked_unknot_components:
        return None
    indices = {c.label: j for j, c in enumerate(link.crossings)}
    if len(indices) != len(link.crossings):
        raise ValueError("Spherogram returned duplicate crossing labels.")
    return link, [indices.get(i) for i in range(n)]


def perform(base, move, site):
    """Expose a single operation for inspecting individual Spherogram sites."""
    proposal = _apply(base, move, site)
    if proposal is None:
        return None
    link, survivors = proposal
    return [list(row) for row in link.PD_code()], survivors


def _pairs(link, rng):
    """Visit every face in random order, then its ordered pairs in random order."""
    faces = sorted(tuple(sorted(map(key, f))) for f in link.faces() if len(f) > 1)
    rng.shuffle(faces)
    for face in faces:
        # Shuffle pair ranks lazily. Long boundary faces should neither
        # dominate the first draw nor force a quadratic list of handles.
        pending = {}
        for end in range(len(face) * (len(face)-1) - 1, -1, -1):
            index = rng.randrange(end + 1)
            rank = pending.get(index, index)
            if index != end:
                pending[index] = pending.get(end, end)
            pending.pop(end, None)
            a, b = divmod(rank, len(face)-1)
            yield face[a], face[b + (b >= a)]


def _counts(cfg):
    """counts[k] contains sizes from which k further deltas fit the bounds."""
    sizes = range(cfg["min_crossings"], cfg["max_crossings"] + 1)
    counts = [set(sizes)]
    shifts = [DELTA[move] for move in cfg["weights"]]
    for _ in range(cfg["steps"]):
        counts.append({n for n in sizes if any(n + d in counts[-1] for d in shifts)})
    return counts


def _step(link, pd, cfg, rng, visited, allowed):
    families = {}
    for move, weight in cfg["weights"].items():
        if len(pd) + DELTA[move] not in allowed:
            continue
        # On a nonempty planar knot there is a face with at least two
        # corners. Defer the much larger pair list until RII+ is drawn.
        if move == "R2+" and len(pd) > 24:
            families[move] = (weight, None)
        else:
            sites = sorted(set(locations(link, move)))
            if sites:
                families[move] = (weight, sites)
    while families:
        move = rng.choices(list(families), [v[0] for v in families.values()])[0]
        _, sites = families.pop(move)
        if sites is None:
            sites = _pairs(link, rng)
        else:
            rng.shuffle(sites)
        for site in sites:
            proposal = _apply(link, move, site)
            if proposal is None:
                continue
            candidate, survivors = proposal
            after = [list(row) for row in candidate.PD_code()]
            sig = signature(after)
            if sig in visited:
                continue
            verify_step(pd, after, move, survivors)
            visited.add(sig)
            # Retain the checked, rebuilt Spherogram link for the next
            # operation. Reindex copies only after recording old row IDs.
            for index, crossing in enumerate(candidate.crossings):
                crossing.label = index
            return candidate, {"move": move, "pd": after, "survivors": survivors}
    return None


def step(pd, cfg, rng, visited):
    """One move without imposing a future path length."""
    link = read_link(pd) if pd else Link([])
    result = _step(link, pd, cfg, rng, visited, range(cfg["min_crossings"], cfg["max_crossings"] + 1))
    return result[1] if result else None


def redraw(source, seed, settings=None, ids=None, next_id=None):
    cfg = options(settings)
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Redraw seed must be an integer from 0 through 4294967295.")
    if not isinstance(source, list):
        raise ValueError("Expected a PD array.")
    n = len(source)
    if not cfg["min_crossings"] <= n <= cfg["max_crossings"]:
        raise ValueError("Starting diagram is outside the requested crossing bounds.")
    if ids is None and next_id is None:
        ids, next_id = list(range(n)), n
    if (type(ids) is not list or len(ids) != n or type(next_id) is not int
            or not 0 <= next_id < 2**53
            or any(type(i) is not int or not 0 <= i < next_id for i in ids) or len(set(ids)) != n):
        raise ValueError("Invalid starting crossing IDs.")
    rng = Random(seed)
    start = signature(source)
    if any(label >= 2**53 for row in source for label in row):
        raise ValueError("Use arc labels below 2^53.")
    base = read_link(source) if source else Link([])
    counts = _counts(cfg)
    if n not in counts[-1]:
        raise ValueError("No distinct legal move sequence fits the requested crossing bounds.")
    rejected = set()
    for attempt in range(1, cfg["attempts"]+1):
        link, pd, current, cursor = base, source, ids, next_id
        visited, history = {start}, []
        for index in range(cfg["steps"]):
            remaining = cfg["steps"] - index - 1
            # Preserve the original sampling for explicitly capped small walks.
            allowed = counts[remaining] if cfg["max_crossings"] > 24 else counts[0]
            result = _step(link, pd, cfg, rng, visited, allowed)
            if result is None:
                if not index:
                    raise ValueError("No distinct legal move within these bounds. Change weights or bounds.")
                break
            link, result = result
            pd = result["pd"]
            # Preserve the original small-diagram normalization and RNG path.
            if remaining and len(pd) <= 24:
                link = read_link(pd) if pd else Link([])
            current, cursor = advance(current, cursor, result["survivors"], len(pd))
            history.append(result)
        if len(history) != cfg["steps"]:
            continue
        # Two differently ordered PDs may admit different geometric layouts.
        layout_key = tuple(map(tuple, pd))
        if layout_key in rejected:
            continue
        try:
            points, gap, anchors = safe_layout(pd)
        except ValueError:
            rejected.add(layout_key)
            continue
        return dict(pd=pd, points=points, clearance=gap, anchors=anchors, seed=seed,
                    moves=[item["move"] for item in history], certificate=history,
                    attempt=attempt, row_ids=current, next_id=cursor)
    reason = "no final layout passed" if rejected else "no full distinct path"
    raise ValueError(f"Walk exhausted {cfg['attempts']} attempts ({reason}). Try fewer steps or another seed.")
