"""Bounded, data-only reader for native Knot Motion Lab recordings.

The digests detect corruption, not authorship. No filenames, module names
or scripts from recorded data are ever resolved or executed.
"""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
from itertools import zip_longest
import json
from math import dist, isfinite
from pathlib import Path
import re
from shutil import disk_usage
from struct import Struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observer
import profiles
import protocol
from protocol import POSITION_LIMIT, require
from router.certificate import _diagram, verify_step

ROOT = Path(__file__).resolve().parent / "recordings"
R7_SOURCE = "274ee4902715250846e41ed68c80b5aa6b9956cad50062acd5ef7dd78c7e45d9"
R6_SOURCE = "248a12de65ad635bbb41fe35f27378a55d10185a5c9e95f91273f34355e5e1bd"
R5_SOURCE = "f8543e88f259f850d532ed792790361c0dfd090875df7086fd8f0714b3a246da"
LEGACY_SOURCES = {R5_SOURCE: "R5", R6_SOURCE: "R6", R7_SOURCE: "R7"}
MIB = 1 << 20
MAX_DATA = 254 * MIB - 65  # reserve two MiB for metadata and its digest
HEADER = Struct("<IiIIII3dII")
POINT = Struct("<3f")
HIT = Struct("<7d")
RELEASE_DELTA = Struct("<d")
FIELDS = ("id", "a", "b", "gap", "turn", "x", "y")
COLUMNS = ("frame", "time_s", "held", "swaps", "clear_ticks", "guard_rejections",
           "hit_count", "ppm", "focus_x", "focus_y", "swapping", "show_ids")


def _plain(path):
    require(not path.is_symlink() and not path.is_junction(), "Recording links are not allowed.")
    return path


def _folder(key):
    require(isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key)
            and not re.fullmatch(r"exports|con|prn|aux|nul|com[0-9]|lpt[0-9]", key, re.I),
            "Invalid recording ID.")
    return _plain(_plain(ROOT) / key)


def _file(key, name, limit):
    path = _plain(_folder(key) / name)
    require(path.is_file() and path.stat().st_size <= limit, f"Missing or oversized {name}.")
    return path


def _json(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Duplicate JSON key.")
        return obj

    def number(s):
        value = float(s)
        require(isfinite(value), "Non-finite JSON number.")
        return value

    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_float=number, parse_constant=number)
        require(isinstance(obj, dict), "Expected a JSON object.")
        if b"\\u" in raw:
            json.dumps(obj, ensure_ascii=False).encode("utf-8")  # reject lone surrogates
        return obj
    except (RecursionError, UnicodeError, json.JSONDecodeError):
        raise ValueError("Malformed recording JSON.") from None


def _uint(x, high=2**53-1):
    return type(x) is int and 0 <= x <= high


def _finite(x):
    return type(x) in (int, float) and abs(x) <= 1e100 and isfinite(x)


def _integer_value(x):
    # Godot decodes the worker's JSON seed and certificate integers as doubles.
    if type(x) is float and x.is_integer() and 0 <= x < 2**53:
        return int(x)
    return x


def _topology(m):
    pd, ids, anchors = m["pd"], m["row_ids"], m["anchors"]
    source, history = m["source_pd"], m["certificate"]
    for diagram in (pd, source):
        require(isinstance(diagram, list) and len(diagram) <= 64, "Invalid PD length.")
        _diagram(diagram)
    require(isinstance(ids, list) and len(ids) == len(pd) and _uint(m["next_id"])
            and all(_uint(i, m["next_id"]-1) for i in ids) and len(set(ids)) == len(ids),
            "Invalid crossing IDs.")
    require(isinstance(anchors, list) and len(anchors) == len(pd)
            and all(isinstance(pair, list) and len(pair) == 2
                    and all(_uint(i, m["body_count"]-1) for i in pair) for pair in anchors),
            "Invalid anchors.")
    require(isinstance(history, list) and len(history) <= 32, "Invalid walk.")
    for step in history:
        require(isinstance(step["pd"], list) and len(step["pd"]) <= 64, "Invalid walk PD.")
        for row in step["pd"]:
            require(isinstance(row, list) and len(row) == 4, "Invalid certificate row.")
            row[:] = map(_integer_value, row)
        require(isinstance(step["survivors"], list), "Invalid survivor map.")
        step["survivors"] = list(map(_integer_value, step["survivors"]))
        verify_step(source, step["pd"], step["move"], step["survivors"])
        source = step["pd"]
    require(source == pd and m["moves"] == [s["move"] for s in history], "Wrong walk endpoint.")


def _check_physics(m):
    # Never supply today's research parameters for an unversioned R5 clip.
    source = m["runtime"].get("source_sha256")
    version = LEGACY_SOURCES.get(source, "")
    legacy, config = bool(version), m["config"]
    validation = "strict"
    if version == "R5":
        require(not any(k in m for k in ("physics_profile", "physics_mode", "physics_fingerprint",
                                          "physics_custom", "physics_overrides"))
                and (config is None or not {"physics_mode", "physics_overrides"}.intersection(config)),
                "Mixed R5 and current metadata.")
        mode, fingerprint, changes = "research", R5_SOURCE, {}
    else:
        preset = m.get("physics_profile")
        require(isinstance(preset, dict), "Missing physics profile.")
        mode = preset.get("mode")
        # Early R6 tapes predate the custom flag. Only exact presets qualify.
        if "custom" not in preset:
            preset = dict(preset, custom=False)
            m["physics_profile"] = preset
        changes = profiles.overrides(preset, legacy_version=version)
        validation = profiles.validation_level(preset)
        fingerprint = preset["sha256"]
        require(m.get("physics_mode", mode) == mode and m.get("physics_fingerprint", fingerprint) == fingerprint
                and m.get("physics_custom", bool(changes)) is bool(changes)
                and profiles.same(m.get("physics_overrides", changes), changes),
                "Inconsistent physics identity.")
        if m["source"] == "agent" or config is not None:
            require(isinstance(config, dict), "Missing agent configuration.")
            profiles.validate_config(preset, config, legacy_version=version)
    require(m.get("legacy", legacy) is legacy and m.get("legacy_version", version) == version,
            "Incorrect legacy version.")
    require(m.get("validation", validation) == validation, "Incorrect validation level.")
    m.update(physics_mode=mode, physics_fingerprint=fingerprint, legacy=legacy,
             legacy_version=version, validation=validation,
             physics_custom=bool(changes), physics_overrides=changes)


def _check_metadata(m, key):
    require(m["schema"] == "knot-tape/1" and m["id"] == key
            and m["source"] in ("player", "agent") and m["hz"] == 60, "Unknown recording.")
    datetime.strptime(m["created_utc"], "%Y-%m-%dT%H:%M:%SZ")
    n, count = m["body_count"], m["frame_count"]
    require(_uint(n, 1280) and n >= 3 and _uint(count) and count > 0 and _uint(m["event_count"]),
            "Invalid counts.")
    m["seed"] = _integer_value(m["seed"])
    require(_uint(m["seed"], 2**32-1) or m["seed"] is None, "Invalid seed.")
    require((m["config"] is None or isinstance(m["config"], dict))
            and isinstance(m["engine"], str) and isinstance(m["physics"], str)
            and isinstance(m["runtime"], dict), "Missing runtime information.")
    require(type(m.get("initial", False)) is bool, "Invalid starting pose flag.")
    if m.get("config_json"):
        require(profiles.same(_json(m["config_json"].encode("utf8")), m["config"]), "Configuration mismatch.")
    _check_physics(m)
    hashes = m["sha256"]
    require(set(hashes) == {"frames.bin", "events.jsonl"} and
            all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()), "Invalid digests.")
    size = _file(key, "frames.bin", MAX_DATA).stat().st_size
    events = _file(key, "events.jsonl", 16*MIB).stat().st_size
    require(count * (HEADER.size + POINT.size*n) <= size and size + events <= MAX_DATA,
            "Truncated or oversized recording.")
    actions, metrics = m["actions"], m["metrics"]
    require(isinstance(actions, list) and _uint(metrics["steps"]) and metrics["steps"] == len(actions)
            and _uint(metrics["swaps"]) and _uint(metrics["ticks"]) and metrics["ticks"] == count-1
            and type(metrics["completed"]) is bool and _finite(metrics["simulation_s"])
            and abs(metrics["simulation_s"] - (count-1)/60) < 1e-7, "Inconsistent metrics.")
    last = 0
    for action in actions:
        require(_uint(action["frame"], count-1) and last <= action["frame"]
                and isinstance(action["op"], str) and action["op"]
                and type(action["ok"]) is bool and isinstance(action["reason"], str),
                "Invalid recorded action.")
        last = action["frame"]
    _topology(m)


def metadata(key):
    raw = _file(key, "meta.json", 2*MIB).read_bytes()
    digest = _file(key, "meta.sha256", 65).read_bytes()
    require(digest == (sha256(raw).hexdigest() + "\n").encode(), "Metadata checksum mismatch.")
    m = _json(raw)
    try:
        _check_metadata(m, key)
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Malformed recording metadata.") from None
    return m


def _summary(m):
    data = {k: m[k] for k in ("id", "source", "created_utc", "hz", "body_count",
                              "frame_count", "event_count", "seed", "metrics",
                              "physics_mode", "physics_fingerprint", "legacy",
                              "physics_custom", "physics_overrides", "legacy_version", "validation")}
    return dict(data, actions_count=len(m["actions"]), swaps=m["metrics"]["swaps"])


def catalog():
    """List finalized metadata. Full payload checks are performed by verify."""
    if not _plain(ROOT).is_dir():
        return []
    result = []
    for directory in ROOT.iterdir():
        try:
            result.append(_summary(metadata(directory.name)))
        except (OSError, ValueError):
            continue
    return sorted(result, key=lambda m: (m["created_utc"], m["id"]), reverse=True)


def _events(m):
    digest = sha256()
    count = last = results = 0
    # Continuations can begin partway through an existing release.
    released = not m.get("initial", False) or m.get("end_reason") == "segment"
    with _file(m["id"], "events.jsonl", 16*MIB).open("rb") as file:
        while line := file.readline(MIB+2):
            require(len(line) <= MIB and line.endswith(b"\n"), "Oversized or truncated event.")
            digest.update(line)
            event = _json(line)
            require(_uint(event.get("frame"), m["frame_count"]-1) and event["frame"] >= last
                    and isinstance(event.get("kind"), str) and 0 < len(event["kind"]) <= 128,
                    "Invalid recording event.")
            if event["kind"] == "result":
                require(results < len(m["actions"]) and type(event.get("ok")) is bool and
                        _encode(event) == _encode(dict(m["actions"][results], kind="result")),
                        "Event does not match action result.")
                results += 1
            if event["kind"] == "input":
                require(all(_finite(event[k]) for k in ("x", "y") if k in event), "Invalid cursor.")
                if event.get("op") == "release":
                    released = True
            elif event["kind"] == "release_delta":
                require(not m["legacy"] and m["physics_mode"] == "gameplay" and released,
                        "Unexpected release_delta event.")
                raw = event.get("dt64")
                require(type(raw) is str and re.fullmatch("[0-9a-f]{16}", raw), "Invalid dt64 encoding.")
                delta, = RELEASE_DELTA.unpack(bytes.fromhex(raw))
                require(0 < delta <= 1, "Invalid release_delta duration.")
            last = event["frame"]
            count += 1
            yield event
    require(results == len(m["actions"]), "Missing result event.")
    require(count == m["event_count"] and digest.hexdigest() == m["sha256"]["events.jsonl"],
            "Event count or checksum mismatch.")


def read_events(key):
    return list(_events(metadata(key)))


def _geometry(f, m):
    points, hits = f["bodies"], f["crossings"]
    initial = f["frame"] == 0 and m.get("initial") is True
    strict = initial or m["validation"] == "strict"
    if m["legacy_version"] == "R5":
        limit, gap = (float("inf") if f["swapping"] else 1.65), 0.25
    else:
        params = m["physics_profile"]["parameters"]
        limit, gap = params["guard_max_link"], params["guard_gap"]
        if f["swapping"] and m["physics_mode"] == "gameplay":
            limit = params["swap_hold_z"] + params["radius"]
    require(all(all(isfinite(v) for v in p) and
                (not strict or 0 < dist(points[i-1], p) < limit + observer.EPS)
                for i, p in enumerate(points)), "Invalid body position or link.")
    measured = sorted(observer._project(points))
    require(len(measured) == len(hits) and (not hits or not f["clear_ticks"]),
            "Wrong projected count or clear counter.")
    by_id = {}
    for h, claim in zip(measured, sorted(hits, key=lambda c: (c["a"], c["b"]))):
        require(claim["id"] not in by_id and h.turn == claim["turn"]
                and 0 <= claim["a"] < claim["b"] < len(points)
                and (not strict or abs(h.gap) >= gap-observer.EPS)
                and all(abs(a-b) <= observer.EPS for a, b in zip(
                    (h.a, h.b, h.gap, *h.xy), (claim[k] for k in ("a", "b", "gap", "x", "y")))),
                "Crossing disagrees with geometry.")
        by_id[claim["id"]] = h
    if initial:
        require(set(by_id) == set(m["row_ids"]), "Initial IDs disagree.")
        observer._initial(m["pd"], m["anchors"],
                          {i: by_id[k] for i, k in enumerate(m["row_ids"])}, len(points))


def _frames(m, check_geometry=True):
    digest = sha256()
    n = m["body_count"]

    def read(size):
        raw = file.read(size)
        require(len(raw) == size, "Truncated frame.")
        digest.update(raw)
        return raw

    with _file(m["id"], "frames.bin", MAX_DATA).open("rb") as file:
        for i in range(m["frame_count"]):
            values = HEADER.unpack(read(HEADER.size))
            frame, held, swaps, clear, guards, count, ppm, x, y, swapping, labels = values
            require(frame == i and -1 <= held < n and count <= 1280 and swapping <= 1 and labels <= 1
                    and ppm > 0 and all(_finite(v) for v in (ppm, x, y)), f"Invalid frame {i}.")
            if i == 0:
                start_swaps = swaps
            else:
                require(0 <= swaps-last_swaps <= 1 and guards >= last_guards, "Counters went backwards.")
            last_swaps, last_guards = swaps, guards
            f = dict(zip(COLUMNS, (i, i/60, *values[1:])))
            # Only bodies use Godot's positive-up Y. Focus and crossing XY
            # already use positive-down coordinates in the native file.
            f["bodies"] = [(x, -y, z) for x, y, z in POINT.iter_unpack(read(n*POINT.size))]
            f["crossings"] = []
            for hit in HIT.iter_unpack(read(count*HIT.size)):
                require(all(isfinite(v) for v in hit) and hit[0].is_integer()
                        and 0 <= hit[0] < 2**53 and hit[4] in (-1, 1), "Invalid crossing.")
                f["crossings"].append(dict(zip(FIELDS, (int(hit[0]), *hit[1:4], int(hit[4]), *hit[5:]))))
            if check_geometry:
                try:
                    _geometry(f, m)
                except ValueError as e:
                    raise ValueError(f"Frame {i}: {e}") from e
            yield f
        require(not file.read(1) and digest.hexdigest() == m["sha256"]["frames.bin"],
                "Frame length or checksum mismatch.")
    threshold = 30
    if m["physics_mode"] == "gameplay":
        params = m["physics_profile"]["parameters"]
        threshold = params["clear_ticks"]
        ground = params["clear_center_z"]
        if clear >= threshold:
            require(all(abs(p[2] - ground) <= params["clear_tolerance"] for p in f["bodies"]),
                    "Gameplay completion claimed above the floor.")
    require(m["metrics"]["swaps"] == swaps-start_swaps
            and m["metrics"]["completed"] == (clear >= threshold and not count), "Incorrect final metrics.")


def _validated(key):
    m = metadata(key)
    for _ in _events(m):
        pass
    return m


def verify(key):
    m = _validated(key)
    for _ in _frames(m):
        pass
    return _summary(m)


# Each automatic cut duplicates exactly one sample. Follow previous links
# backwards from a sealed tail only. Never search other recording folders.
_MAX_VOLUMES = 128
_CHAIN_FIELDS = ("source", "engine", "physics", "hz", "runtime", "physics_profile",
                 "body_count", "pd", "row_ids", "next_id", "anchors", "source_pd",
                 "seed", "moves", "certificate", "attempt", "walk", "warmup",
                 "config", "config_json")
_PLAYER_ENDS = ("save", "library", "mode", "change", "idle", "quit", "resimulation", "release_check")


def _lineage(tail):
    ids = []
    ticks = 0
    key = tail
    while True:
        require(key not in ids and len(ids) < _MAX_VOLUMES, "Cyclic or oversized recording chain.")
        m = metadata(key)
        require(not m["legacy"], f"{m['legacy_version']} recording cannot be resimulated here.")
        if not ids:
            last = m
            require(m.get("end_reason") != "segment", "Pass the final volume ID, not a split point.")
            ends = _PLAYER_ENDS if m["source"] == "player" else ("experiment",)
            require(m.get("end_reason") in ends, "Unknown or incomplete recording tail.")
        else:
            require(m.get("end_reason") == "segment", "Continuation after a manual stop or idle timeout.")
            require(m["frame_count"] > 1, "Empty intermediate volume.")
            for field in _CHAIN_FIELDS:
                require(m.get(field) == last.get(field), f"Volume {key}: inconsistent {field}.")
        ids.append(key)
        ticks += m["frame_count"] - 1
        previous = m.get("previous")
        if m.get("initial") is True:
            require(previous == "", "Unexpected predecessor on the initial volume.")
            break
        require(m.get("initial") is False and isinstance(previous, str) and previous,
                "Missing predecessor or unsettled continuation.")
        key = previous
    if last["source"] == "player":
        require(ticks <= 999_000, "Player recording exceeds the rerun tick budget.")
        require(_uint(last.get("warmup"), 180) and last["warmup"] > 0, "Invalid player warmup.")
    return ids[::-1]


def _check_boundary(prev, now):
    if prev is not None:
        require(all(prev[k] == now[k] for k in prev if k not in ("frame", "time_s")),
                "Split boundary does not repeat the preceding final sample.")


def _check_requests(ids):
    """Validate transactions across cuts, without concatenating the event files."""
    first = metadata(ids[0])
    agent = first["source"] == "agent"
    if agent:
        config = protocol.configuration(_json(first["config_json"].encode("utf8")))
        require(profiles.same(config, first["config"]), "Noncanonical agent input.")
        requests = config["actions"]
    completed = 0
    pending = None
    released = False
    for key in ids:
        # Recorder.sample resets only the local start index on a cut.
        start = 0
        for event in _events(metadata(key)):
            kind, op = event["kind"], event.get("op")
            if kind == "request":
                require(agent and pending is None and completed < len(requests)
                        and profiles.same(event.get("action"), requests[completed]),
                        "Missing, reordered or unexpected agent request.")
                pending = requests[completed]["op"]
            elif kind == "input":
                if op == "release":
                    released = True
                if not agent and op == "press" and event.get("button") in (1, 2):
                    require(pending is None, "Overlapping player actions.")
                    start = event["frame"]
                    pending = "drag" if event["button"] == 1 else "swap"
            elif kind == "release_delta":
                require(released, "Release clock without a preceding release.")
            elif kind == "result":
                require(pending is not None and pending == op, "Orphaned or mismatched result.")
                if agent:
                    require(profiles.same(event.get("request"), requests[completed]),
                            "Agent result does not match request.")
                else:
                    require(event.get("start_frame") == start, "Wrong local action start frame.")
                completed += 1
                pending = None
            else:
                raise ValueError("Unexpected event in recording chain.")
    # The window may close mid-gesture. Reproduce only the observed prefix
    # and require the same pending operation on the independently sealed copy.
    if not agent and pending is not None and metadata(ids[-1])["end_reason"] in ("quit", "resimulation"):
        return pending
    require(pending is None and (not agent or completed == len(requests)), "Interrupted action sequence.")
    return None


def replay_chain(tail):
    """Verify a complete input run and return its IDs, earliest first."""
    try:
        ids = _lineage(tail)
        _check_requests(ids)
        prev = None
        for key in ids:
            for f in _frames(metadata(key)):
                if not f["frame"]:
                    _check_boundary(prev, f)
                prev = f
        return ids
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"Cannot rerun recording: {exc} Use --watch or --export on a valid volume.") from exc


def compare_chain(original, replay):
    """Verify matching cuts and all original/resimulated samples, one volume at a time."""
    try:
        require(0 < len(original) == len(replay) <= _MAX_VOLUMES, "Different number of volumes.")
        require(set(original).isdisjoint(replay), "Expected independent replay recordings.")
        for ids in (original, replay):
            require(list(ids) == _lineage(ids[-1]), "Missing or reordered replay volumes.")
        require(_check_requests(original) == _check_requests(replay), "Different unfinished player action.")
        previous = (None, None)
        worst = 0.0
        for left_id, right_id in zip(original, replay, strict=True):
            drift, previous = _compare(metadata(left_id), metadata(right_id), previous)
            worst = max(worst, drift)
        return worst
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"Replay comparison failed: {exc} Use --watch on the original volume.") from exc


def _timing(m):
    """Stream input and release timing in file order while validating all events."""
    for event in _events(m):
        if event["kind"] == "release_delta":
            yield event["frame"], event["kind"], event["dt64"]
        elif m["physics_mode"] == "gameplay" and event["kind"] == "input":
            yield event["frame"], event["kind"], event.get("op")


def compare(left_id, right_id):
    """Compare physics ticks and release timing independently of presentation."""
    return _compare(metadata(left_id), metadata(right_id), (None, None))[0]


def _compare(left, right, previous):
    require(not left["legacy"] and not right["legacy"], "R5, R6 and R7 recordings cannot verify a current rerun.")
    fields = ["physics_mode", "physics_fingerprint", "physics_profile", "hz", "engine", "source", "physics", "body_count", "frame_count", "pd", "row_ids", "anchors",
              "next_id", "actions", "metrics"]
    if left["source"] == "agent":
        fields.extend(("seed", "source_pd", "moves", "certificate", "config"))
    require(protocol.runtime_matches(left["runtime"], right["runtime"]), "Different runtime.")
    for name in fields:
        require(left[name] == right[name], f"Different {name}.")
    for a, b in zip_longest(_timing(left), _timing(right)):
        require(a == b, "Different input or release_delta timing.")
    worst = 0.0
    for a, b in zip(_frames(left), _frames(right), strict=True):
        i = a["frame"]
        if i == 0:
            _check_boundary(previous[0], a)
            _check_boundary(previous[1], b)
        for name in ("held", "swaps", "clear_ticks", "guard_rejections", "swapping", "hit_count"):
            require(a[name] == b[name], f"Frame {i}: different {name}.")
        target = {h["id"]: h for h in b["crossings"]}
        for h in a["crossings"]:
            other = target.get(h["id"])
            require(other is not None and other["gap"]*other["turn"]*h["gap"]*h["turn"] > 0,
                    f"Frame {i}: different signed crossing IDs.")
            order = ("a", "b") if h["turn"] == other["turn"] else ("b", "a")
            require(all(observer._distance(h[k], other[j], left["body_count"]) <= 1.25
                        for k, j in zip(("a", "b"), order)), f"Frame {i}: crossing identity moved.")
        error = max(dist(x, y) for x, y in zip(a["bodies"], b["bodies"]))
        require(error <= POSITION_LIMIT, f"Frame {i}: position drift {error:.8f}.")
        worst = max(worst, error)
    return worst, (a, b)


def _encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _cell(value):
    """Neutralize spreadsheet formulas. The JSON payload retains the original."""
    if not isinstance(value, str):
        return value if type(value) in (bool, int, float) or value is None else _encode(value)
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def _destination(key):
    parent = _plain(ROOT / "exports")
    parent.mkdir(exist_ok=True)
    sequence = 1
    while True:
        path = parent / (key if sequence == 1 else f"{key}-{sequence}")
        try:
            path.mkdir()
            return path
        except FileExistsError:
            sequence += 1


def _space():
    require(disk_usage(ROOT).free > 1024*MIB + 32*MIB, "Keep 1 GiB free for local recordings.")


def export(key):
    """Validate before creating a fresh directory. Write metadata last."""
    m = _validated(key)
    for _ in _frames(m):
        pass
    _space()
    path = _destination(key)

    def create(name):
        return (path / name).open("x", encoding="utf-8", newline="")

    with create("trajectory.jsonl") as timeline, create("frames.csv") as ff, \
            create("bodies.csv") as bf, create("crossings.csv") as cf:
        frames, bodies, hits = map(csv.writer, (ff, bf, cf))
        identity = {k: m[k] for k in ("physics_mode", "physics_fingerprint", "physics_custom",
                                      "legacy_version", "validation")}
        frames.writerow((*COLUMNS, *identity))
        bodies.writerow(("frame", "body", "x", "y", "z"))
        hits.writerow(("frame", *FIELDS))
        cells = 0
        for f in _frames(m, check_geometry=False):
            i = f["frame"]
            cells += len(f["bodies"]) + len(f["crossings"]) + 1
            if cells >= 16384:
                _space()
                cells = 0
            f.update(identity)
            timeline.write(_encode(f) + "\n")
            frames.writerow([f[k] for k in COLUMNS] + list(identity.values()))
            bodies.writerows((i, j, *point) for j, point in enumerate(f["bodies"]))
            hits.writerows((i, *(h[k] for k in FIELDS)) for h in f["crossings"])
    with create("events.csv") as ef, create("events.jsonl") as raw:
        events = csv.writer(ef)
        names = ("frame", "kind", "op", "ok", "reason", "x", "y", "dt64")
        events.writerow((*names, "payload_json"))
        pending = 0
        for event in _events(m):
            line = _encode(event)
            pending += len(line)
            if pending >= 4*MIB:
                _space()
                pending = 0
            events.writerow([_cell(event.get(k)) for k in names] + [line])
            raw.write(line + "\n")
    m["coordinates"] = "Bodies and hits: x right, y down, z toward viewer. Time in seconds from frame 0."
    _space()
    for name, data in (("actions", m["actions"]), ("metrics", m["metrics"]), ("metadata", m)):
        with create(name + ".json") as file:
            file.write(_encode(data) + "\n")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", required=True, metavar="ID")
    try:
        print(export(parser.parse_args().export))
    except (ValueError, OSError) as error:
        sys.exit(f"Recording export failed: {error}")
