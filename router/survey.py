"""Measure certified proposal diversity and repeatability before physics."""
from collections import Counter
from hashlib import sha256
import json
import sys

from moves import signature
from worker import example, route


def sample(size, seeds):
    pd = example(size)
    source = json.dumps(pd)
    moves = Counter()
    lengths = Counter()
    failures = Counter()
    signatures = set()
    raw = set()
    digest = sha256()
    attempts = 0
    for seed in seeds:
        try:
            result = route(source, "redraw", seed)
        except ValueError as error:
            failures[str(error)] += 1
            continue
        digest.update(json.dumps(result, sort_keys=True, allow_nan=False).encode() + b"\n")
        attempts += result["attempt"]
        if result != route(source, "redraw", seed):
            raise RuntimeError(f"Inconsistent redraw for size {size} and seed {seed}")
        signed = signature(result["pd"])
        if signed == signature(pd):
            raise RuntimeError(f"Repeated source diagram for size {size} and seed {seed}")
        moves.update(result["moves"])
        lengths[len(result["pd"])] += 1
        signatures.add(signed)
        raw.add(json.dumps(result["pd"]))
    return dict(source_rows=size, attempts=attempts, sha256=digest.hexdigest(), accepted=lengths.total(), unique_pd=len(raw),
                unique_signed=len(signatures), moves=dict(moves), endpoints=dict(lengths), rejected=dict(failures))


if __name__ == "__main__":
    if sys.argv[1:] == ["--large"]:
        grid = [(n, 8) for n in (22, 23, 24)]
        grid += [(n, 4) for n in (25, 32, 40, 47, 48, 56, 60, 62, 63)]
    elif not sys.argv[1:]:
        grid = [(n, 32) for n in (3, 5, 10, 13)]
    else:
        raise SystemExit("Use survey.py [--large]")
    rejected = 0
    for n, count in grid:
        row = sample(n, range(count))
        print(json.dumps(row, sort_keys=True), flush=True)
        rejected += count - row["accepted"]
    if rejected:
        raise SystemExit(f"{rejected} rejected walks on this grid.")
