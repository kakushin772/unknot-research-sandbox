"""Single-component validation, signed walks and Spherogram round trips."""
from collections import defaultdict
from walk_spec import LIMIT as MAX_ROUTED_CROSSINGS

MAX_CROSSINGS = 128


def embedding(pd):
    """Check the crossing rotation system and return edge partners and one traversal."""
    if not isinstance(pd, list) or len(pd) > MAX_CROSSINGS:
        raise ValueError(f"expected a PD array with at most {MAX_CROSSINGS} crossings")
    edges = defaultdict(list)
    for i, row in enumerate(pd):
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("each crossing must have four cyclic arc labels")
        for j, label in enumerate(row):
            if type(label) is not int or label < 0:
                raise ValueError("arc labels must be nonnegative integers")
            edges[label].append((i, j))
    if not pd:
        return {}, []
    if any(len(ends) != 2 for ends in edges.values()):
        raise ValueError("each arc label must occur twice")
    partners = {a: b for a, b in edges.values()} | {b: a for a, b in edges.values()}
    start = (0, 0)
    here = start
    walk, visited = [], set()
    while here not in visited:
        i, j = here
        out = (i, (j + 2) % 4)
        if out in visited:
            break
        walk.append((here, out))
        visited.update((here, out))
        here = partners[out]
    if here != start or len(visited) != 4 * len(pd):
        raise ValueError("expected one closed rope component")
    # The cyclic crossing order gives a cellular orientable embedding.
    # V-E+F must be 2 for a classical planar diagram.
    seen, faces = set(), 0
    for port in partners:
        if port in seen:
            continue
        faces += 1
        while port not in seen:
            seen.add(port)
            i, j = partners[port]
            port = i, (j + 1) % 4
    if faces != len(pd) + 2:
        raise ValueError("crossing rotation does not embed in the plane")
    return partners, walk


def signature(pd):
    _, walk = embedding(pd)
    if not walk:
        return ()
    outgoing = defaultdict(dict)
    for _, (i, j) in walk:
        outgoing[i][j % 2] = j
    visits = [(i, j % 2, (outgoing[i][1] - outgoing[i][0]) % 4)
              for (i, j), _ in walk]

    # Only starts with the lexicographically least visit can win. Stop
    # normalizing a rotation the instant its prefix is already worse.
    least = min((over, sign) for _, over, sign in visits)
    best = None
    for order in (visits, visits[::-1]):
        doubled = order * 2
        for k, (_, over, sign) in enumerate(order):
            if (over, sign) != least:
                continue
            names, key = {}, []
            tied = best is not None
            for pos in range(len(order)):
                i, branch, turn = doubled[k + pos]
                visit = (names.setdefault(i, len(names)), branch, turn)
                if tied:
                    if visit > best[pos]:
                        break
                    tied = visit == best[pos]
                key.append(visit)
            else:
                best = tuple(key)
    return best


def library():
    try:
        from spherogram import Link
    except (ImportError, OSError) as e:
        raise ValueError("Spherogram unavailable. Check the sandbox virtual environment. Current knot kept.") from e
    return Link


def read_link(pd):
    embedding(pd)
    if not pd:
        raise ValueError("Spherogram needs a nonempty single-knot diagram.")
    link = library()(pd)
    rows = [list(row) for row in link.PD_code()]
    if len(link.link_components) != 1 or signature(rows) != signature(pd):
        raise ValueError("PD does not round-trip through Spherogram. Current knot kept.")
    return link
