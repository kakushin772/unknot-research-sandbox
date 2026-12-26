"""Bound and compare local research runs. Only the game executes actions."""
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from math import dist, isfinite
from pathlib import Path
import json
import platform

import profiles
from observer import validate
from router.walk_spec import LIMIT, advance, options

ROOT = Path(__file__).resolve().parent
SCHEMA = "free-mode/1"
POSITION_LIMIT = 0.02
V100_SOURCE = "ff05450353e6a2aa7591b10de6d06916fdc228cd07473584c841fc8f2ec109f2"

# Ordered as in the v1.0.0 checkout. Name every new runtime input here.
# Extra files in a researcher's checkout must not change the simulation ID.
RUNTIME_FILES = (
    "board.gd", "board.tscn", "boot_profile.py", "check.gd", "config_store.py",
    "cord.gdshader", "dual_review.py", "experiment.gd", "gameplay_motion.gd",
    "gameplay_rope.gd", "inspect_motion.py", "mode_check.gd", "observer.py",
    "physics_panel.gd", "physics_schema.json", "profiles.json", "profiles.py",
    "project.godot", "projection.gd", "protocol.py", "record_check.gd", "recorder.gd",
    "recording.py", "release_check.gd", "release_oracle.gd", "requirements.txt", "review.py",
    "review_custom.py", "review_recordings.py", "rope.gd", "router/certificate.py",
    "router/geometry.py", "router/layout.py", "router/moves.py", "router/survey.py",
    "router/walk.py", "router/walk_spec.py", "router/worker.py", "start.py", "sweep.gd",
    "tape.gd", "theater.gd", "walk_check.gd",
)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read_json(path, size_limit):
    require(path.is_file() and path.stat().st_size <= size_limit, "Missing or oversized JSON file.")
    def unique(pairs):
        data = dict(pairs)
        require(len(data) == len(pairs), "Duplicate object key.")
        return data
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def integer(value, low, high, name):
    require(type(value) is int and low <= value <= high, f"{name} must be an integer in [{low}, {high}].")


def configuration(data):
    require(isinstance(data, dict), "Expected a configuration object.")
    cfg = {"redraw": False, "rest": 0, "physics_mode": profiles.DEFAULT, **data}
    require(cfg["physics_mode"] in profiles.MODES, "physics_mode must be gameplay or research.")
    changes = {}
    if "physics_overrides" in cfg:
        changes = profiles.normalize(cfg["physics_mode"], cfg.pop("physics_overrides"))
    source = "example" if "example" in cfg else "pd"
    if cfg["redraw"] is True:
        if "walk" in cfg:
            require(type(cfg["walk"]) is dict, "walk must be an object.")
        cfg["walk"] = options(cfg.get("walk"))
    require(set(cfg) == {"protocol", source, "seed", "redraw", "rest", "actions", "physics_mode"} | ({"walk"} if cfg["redraw"] else set())
            and cfg["protocol"] == SCHEMA, "Use free-mode/1, one source, seed and actions.")
    integer(cfg["seed"], 0, 2**32-1, "seed")
    integer(cfg["rest"], 0, 180, "rest")
    require(type(cfg["redraw"]) is bool, "redraw must be boolean.")
    if source == "example":
        require(type(cfg[source]) is int and cfg[source] in (3, 5, 10, 13, *range(16, LIMIT + 1)), "Unknown example.")
    else:
        require(isinstance(cfg[source], str) and 0 < len(cfg[source]) <= 16384,
                "pd must be a nonempty string containing PD syntax or JSON.")
    require(isinstance(cfg["actions"], list) and len(cfg["actions"]) <= 64, "Expected 0 to 64 actions.")
    for i, action in enumerate(cfg["actions"]):
        require(isinstance(action, dict), f"Action {i} must be an object.")
        op = action.get("op")
        fields = {"drag": {"op", "body", "delta", "ticks"}, "swap": {"op", "id"}, "wait": {"op", "ticks"}}
        require(isinstance(op, str) and set(action) == fields.get(op), f"Invalid action {i} or fields.")
        if op == "swap":
            integer(action["id"], 0, 2**31-1, "id")
        else:
            integer(action["ticks"], 1, 300, "ticks")
        if op == "drag":
            integer(action["body"], 0, 2**31-1, "body")
            delta = action["delta"]
            require(isinstance(delta, list) and len(delta) == 2 and
                    all(type(d) in (int, float) and isfinite(d) and abs(d) <= 50 for d in delta),
                    "Drag delta must be two finite values within ±50.")
    if changes:
        cfg["physics_overrides"] = changes
    return cfg


def source_sha256(root=ROOT):
    """Hash the explicit runtime files, preserving the original byte framing."""
    digest = sha256()
    for name in RUNTIME_FILES:
        digest.update(name.encode("utf-8") + b"\0")
        digest.update((root / name).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def runtime():
    packages = {}
    for pin in (ROOT / "requirements.txt").read_text().splitlines():
        name, expected = pin.split("==")
        require(version(name) == expected, f"Install {pin} before running an experiment.")
        packages[name] = expected
    return {"python": platform.python_version(), "packages": packages, "jolt": "0.13.0-stable",
            "source_sha256": source_sha256(ROOT)}


def runtime_matches(recorded, current):
    """Admit identical runtimes or one pinned forward replay. Still verify the rerun."""
    if type(recorded) is not dict or type(current) is not dict:
        return False
    if recorded == current:
        return True
    if recorded.get("source_sha256") != V100_SOURCE or recorded != dict(current, source_sha256=V100_SOURCE):
        return False
    # The release pin must be outside its own digest. Recompute the live
    # runtime so a stale or caller-supplied candidate cannot grant compatibility.
    try:
        pin = read_json(ROOT / "runtime_compat.json", 256)
        return pin == {"v1.0.1": current.get("source_sha256")} and current == runtime()
    except (OSError, PackageNotFoundError, ValueError, RecursionError):
        return False


def audit_walk(trace):
    # Reconstruct the mathematical path from the evidence, without
    # trusting the native driver or importing Spherogram.
    from router.certificate import verify_step
    source = trace["source_pd"]
    cfg = trace["config"]
    if not cfg["redraw"]:
        require(source == trace["pd"] and trace["moves"] == [] and
                trace.get("certificate", []) == [] and trace.get("attempt", 0) == 0 and
                trace.get("row_ids", list(range(len(source)))) == list(range(len(source))) and
                trace.get("next_id", len(source)) == len(source), "Unexpected redraw.")
        return
    spec = cfg["walk"]
    history = trace["certificate"]
    require(type(history) is list and len(history) == spec["steps"], "Incomplete walk.")
    integer(trace["attempt"], 1, spec["attempts"], "attempt")
    current = source
    ids, cursor = list(range(len(source))), len(source)
    for item in history:
        require(type(item) is dict and set(item) == {"move", "pd", "survivors"}, "Invalid certificate.")
        move, after, survivors = item["move"], item["pd"], item["survivors"]
        require(move in spec["weights"] and
                spec["min_crossings"] <= len(current) <= spec["max_crossings"] and
                spec["min_crossings"] <= len(after) <= spec["max_crossings"], "Move outside walk policy.")
        verify_step(current, after, move, survivors)
        ids, cursor = advance(ids, cursor, survivors, len(after))
        current = after
    require(trace["moves"] == [item["move"] for item in history] and current == trace["pd"] and
            trace["row_ids"] == ids and trace["next_id"] == cursor, "Incorrect walk endpoint or IDs.")


def audit(trace):
    require(isinstance(trace, dict) and trace.get("schema") == SCHEMA, "Unknown trace schema.")
    require(configuration(trace.get("config")) == trace["config"], "Incomplete replay configuration.")
    audit_walk(trace)
    validate(trace, require_profile=True)
    require(trace["hz"] == 60 and trace["physics"] == "JoltPhysicsServer3D", "Expected 60 Hz Jolt.")
    for state in [trace["initial"]] + [s["state"] for s in trace["steps"]]:
        available = state["available"]
        ids = {h["id"] for h in state["crossings"]}
        for key, valid in (("drag", range(len(state["bodies"]))), ("swap", ids)):
            indices = available[key]
            require(isinstance(indices, list) and all(type(i) is int and i in valid for i in indices)
                    and len(set(indices)) == len(indices), "Invalid action candidates.")
        require(available["wait"] is True, "Wait must remain available.")
    metrics = trace["metrics"]
    require(abs(metrics["simulation_s"] - metrics["ticks"] / 60) < 1e-9 and isfinite(metrics["wall_ms"])
            and metrics["wall_ms"] >= 0, "Inconsistent timing.")


def compare(a, b):
    """Replay from inputs. No saved transform is injected into the game."""
    audit(a)
    audit(b)
    require(runtime_matches(a.get("runtime"), b.get("runtime")), "Different runtime.")
    for field in ("config", "engine", "physics_profile", "physics", "hz", "source_pd", "pd", "anchors", "moves"):
        require(a[field] == b[field], f"Different {field}.")
    for field in ("certificate", "row_ids", "next_id", "attempt"):
        require(a.get(field) == b.get(field), f"Different {field}.")
    worst = 0.0
    for i, (left, right) in enumerate(zip([{"state": a["initial"]}] + a["steps"],
                                           [{"state": b["initial"]}] + b["steps"])):
        for field in ("ok", "reason", "ticks"):
            require(left.get(field) == right.get(field), f"Boundary {i}: different {field}.")
        x, y = left["state"], right["state"]
        for field in ("clear_ticks", "guard_rejections", "swaps", "pixels_per_unit"):
            require(x[field] == y[field], f"Boundary {i}: different {field}.")
        for key in ("drag", "swap"):
            require(set(x["available"][key]) == set(y["available"][key]),
                    f"Boundary {i}: different {key} candidates.")
        def signed(state):
            return sorted((h["id"], h["turn"]*h["gap"] > 0) for h in state["crossings"])
        require(signed(x) == signed(y), f"Boundary {i}: different signed IDs.")
        require(len(x["bodies"]) == len(y["bodies"]), "Different chain length.")
        error = max(dist(p, q) for p, q in zip(x["bodies"], y["bodies"]))
        require(error <= POSITION_LIMIT, f"Boundary {i}: replay drift {error:.6f} > {POSITION_LIMIT}.")
        worst = max(worst, error)
    return worst
