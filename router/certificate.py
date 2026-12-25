"""Verify a single classical Reidemeister step using only its two PDs.

The proof fixes crossing identity via survivors. A visit records its row,
over/under and the rotation from the incoming under port to the incoming
over port. Reversing the knot shifts both ports by two, preserving rotation.
The empty PD denotes a single simple circle in this certificate format.
"""


def _diagram(pd):
    """Return a signed Gauss word and face boundaries as word-edge indices."""
    if not isinstance(pd, list):
        raise ValueError("expected a PD array")
    if not pd:
        return [], []
    edges = {}
    for row, labels in enumerate(pd):
        if not isinstance(labels, list) or len(labels) != 4:
            raise ValueError("PD row must contain four ports")
        for port, label in enumerate(labels):
            if type(label) is not int or label < 0:
                raise ValueError("invalid PD label")
            edges.setdefault(label, []).append((row, port))
    if any(len(ends) != 2 for ends in edges.values()):
        raise ValueError("each PD edge needs two ends")
    mate = {}
    for a, b in edges.values():
        mate[a], mate[b] = b, a

    # Traverse straight across each vertex. Every row must be encountered
    # exactly once below and once above on the same closed component.
    row, port = 0, 0
    entered = {}
    edge_at = {}
    for i in range(2 * len(pd)):
        key = row, port % 2
        if key in entered:
            raise ValueError("multiple components")
        entered[key] = port
        out = (port + 2) % 4
        edge_at[pd[row][out]] = i
        row, port = mate[row, out]
    if (row, port) != (0, 0):
        raise ValueError("open traversal")
    word = [(v, level, (entered[v, 1] - entered[v, 0]) % 4) for v, level in entered]

    # On the oriented rotation surface, following an edge and advancing
    # one port walks a face. V - E + F = 2 excludes virtual diagrams.
    faces = []
    seen = set()
    for start in mate:
        if start in seen:
            continue
        here = start
        face = []
        while here not in seen:
            seen.add(here)
            row, port = here
            face.append(edge_at[pd[row][port]])
            v, j = mate[here]
            here = v, (j + 1) % 4
        faces.append(face)
    if len(faces) != len(pd) + 2:
        raise ValueError("nonplanar crossing rotation")
    return word, faces


def _same(a, b):
    """Cyclic start and whole-component direction are the only freedoms."""
    if len(a) != len(b):
        return False
    if not a:
        return True
    if a[0] not in b:
        return False
    start = b.index(a[0])
    return any(all(visit == b[(start + step*i) % len(b)] for i, visit in enumerate(a))
               for step in (1, -1))


def _disks(word, faces, size):
    """Identify empty monogons, removable bigons and movable triangles."""
    for face in faces:
        if len(face) != size:
            continue
        pairs = [(i, (i+1) % len(word)) for i in face]
        slots = {i for pair in pairs for i in pair}
        rows = frozenset(word[i][0] for i in slots)
        if len(rows) != size or len(slots) != 2*size:
            continue
        levels = sorted(word[i][1] + word[j][1] for i, j in pairs)
        if size == 2:
            # One arc is over at both ends, the other under. The pair
            # must have opposite crossing signs in the oriented knot.
            if levels != [0, 2] or len({word[i][2] for i in slots}) != 2:
                continue
        if size == 3 and levels != [0, 1, 2]:
            # A cyclic over/under relation has no top or bottom strand.
            continue
        yield rows, pairs


def _rename(word, ids):
    return [(ids[row], level, turn) for row, level, turn in word]


def verify_step(before, after, move, survivors) -> None:
    """Check R1+, R1-, R2+, R2- or R3, raising ValueError on any mismatch.

    survivors[old_row] is the new row number, or None for a deleted row.
    PD edge labels are local to each diagram and may be freely renumbered.
    """
    if move not in ("R1+", "R1-", "R2+", "R2-", "R3"):
        raise ValueError("unknown Reidemeister move")
    old, old_faces = _diagram(before)
    new, new_faces = _diagram(after)
    if not isinstance(survivors, list) or len(survivors) != len(before):
        raise ValueError("expected one survivor entry per old row")
    inverse = {}
    for i, j in enumerate(survivors):
        if j is not None:
            if type(j) is not int or not 0 <= j < len(after) or j in inverse:
                raise ValueError("survivors must map injectively into the new rows")
            inverse[j] = i
    removed = {i for i, j in enumerate(survivors) if j is None}
    added = set(range(len(after))) - inverse.keys()
    size = int(move[1])
    if (len(removed), len(added)) != (size if move.endswith("-") else 0,
                                      size if move.endswith("+") else 0):
        raise ValueError("wrong number of added or deleted crossings")

    if move == "R3":
        target = _rename(new, inverse)
        final_disks = {rows for rows, _ in _disks(target, new_faces, 3)}
        for rows, pairs in _disks(old, old_faces, 3):
            if rows not in final_disks:
                continue
            # Exchange the two consecutive visits on each of the three
            # strands. Their individual heights and signs must not change.
            candidate = old.copy()
            for i, j in pairs:
                candidate[i], candidate[j] = old[j], old[i]
            if _same(candidate, target):
                return
        raise ValueError("expected one height-ordered triangular slide")

    # An insertion must be the inverse of a verified deletion. Match every
    # untouched signed visit under the *specified* row correspondence.
    if added:
        large, faces, affected = new, new_faces, added
        small = _rename(old, survivors)
    else:
        large, faces, affected = old, old_faces, removed
        small = _rename(new, inverse)
    if not any(rows == affected for rows, _ in _disks(large, faces, size)):
        raise ValueError("changed crossings do not bound a removable disk")
    if not _same([visit for visit in large if visit[0] not in affected], small):
        raise ValueError("signed traversal changed outside the move")
