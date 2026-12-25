"""Physics presets, sparse custom parameters and Godot JSON validation."""
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path


FILE = Path(__file__).resolve().with_name("profiles.json")
SCHEMA_FILE = FILE.with_name("physics_schema.json")
MODES = ("gameplay", "research")
DEFAULT = "gameplay"


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field in physics settings.")
    return result


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _read(path):
    settings = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    if (type(settings) is not dict or set(settings) != set(MODES) or
            any(type(p) is not dict or not p for p in settings.values())):
        raise ValueError(f"{path.name} must contain gameplay and research.")
    return settings


def _base(mode, *, legacy_version=""):
    if mode not in MODES:
        raise ValueError("physics_mode must be gameplay or research.")
    base = _read(FILE)[mode]
    if legacy_version not in ("", "R6", "R7"):
        raise ValueError("Unsupported profile version.")
    if legacy_version and mode == "gameplay":
        # The render delta clock was introduced in R8.
        base.pop("release_clock")
        base.update(revision="r7-stable-1", release_ticks=30)
    if legacy_version == "R6" and mode == "gameplay":
        # R6 used fixed booleans for both guards. Its numeric tunables are
        # unchanged, and _normalize excludes fixed fields, including booleans.
        base.update(revision="r6-stable-adaptation-1", guard_rollback=True, guard_single_flip=True)
        for key in ("stable_frame_limit", "stable_link_limit", "stable_stretch_passes", "stable_stretch_speed"):
            base.pop(key, None)
    return base


def _number(x):
    return type(x) is int or (type(x) is float and isfinite(x))


def _normalize(mode, values, base):
    if type(values) is not dict:
        raise ValueError("physics_overrides must be an object.")
    if not values:
        return {}
    schema = _read(SCHEMA_FILE)[mode]
    changes = {}
    for key, value in values.items():
        if key not in schema or not _number(base.get(key)):
            raise ValueError(f"Unknown or fixed {mode} parameter: {key}.")
        rule = schema[key]
        if type(rule) is not dict or not all(_number(rule.get(k)) for k in ("min", "max", "step")):
            raise ValueError(f"Invalid parameter schema for {key}.")
        low, high, step = rule["min"], rule["max"], rule["step"]
        if step <= 0 or low > high:
            raise ValueError(f"Invalid parameter bounds for {key}.")
        if not _number(value) or not low <= value <= high:
            raise ValueError(f"{key} must be a number in [{low}, {high}].")
        if step >= 1 and int(value) != value:
            raise ValueError(f"{key} must be an integer.")
        # Retain the original JSON representation for unchanged defaults.
        if not same(value, base[key]):
            # Keep Godot JSON round-trips stable well below the smallest UI step.
            clean = int(value) if step >= 1 else (round(float(value), 12) or 0.0)
            if not same(clean, base[key]):
                changes[key] = clean
    return changes


def normalize(mode, overrides):
    """Validate a sparse object, discarding values equal to preset defaults."""
    return _normalize(mode, overrides, _base(mode))


def _profile(mode, base, changes):
    params = {**base, **changes}
    if mode == "gameplay" and "guard_rollback" in params:
        params["guard_single_flip"] = bool(params["guard_rollback"])
    item = {"mode": mode, "parameters": params}
    item["sha256"] = sha256(_canonical(item)).hexdigest()
    item["custom"] = bool(changes)
    return item


def profiles():
    """Fingerprint the original JSON numbers before the engine converts them."""
    presets = _read(FILE)
    return {mode: _profile(mode, presets[mode], {}) for mode in MODES}


def profile(mode, overrides=None):
    base = _base(mode)
    changes = {} if overrides is None else _normalize(mode, overrides, base)
    return _profile(mode, base, changes)


def same(a, b):
    # JSON numbers pass through a Godot double. Never accept True as 1.
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b or (type(a) is float and type(b) is float and abs(a-b) <= 1e-12)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def overrides(value, *, legacy_version=""):
    """Recover sparse settings only from a fully verified profile."""
    if type(value) is not dict or type(value.get("parameters")) is not dict:
        raise ValueError("Expected a complete physics profile.")
    mode = value.get("mode")
    base = _base(mode, legacy_version=legacy_version)
    # A derived field is never an input. The full comparison below still
    # checks its value and type against the reconstructed setting.
    sparse = {k: v for k, v in value["parameters"].items()
              if k != "guard_single_flip" and (k not in base or not same(v, base[k]))}
    changes = _normalize(mode, sparse, base)
    if not same(value, _profile(mode, base, changes)):
        raise ValueError("Physics profile or fingerprint differs from its parameters.")
    return changes


def validate(value, mode):
    """Check mode, permitted parameters and fingerprint against this checkout."""
    if type(value) is not dict or value.get("mode") != mode:
        raise ValueError("Physics mode mismatch.")
    overrides(value)


def validate_config(value, config, *, legacy_version=""):
    """An experiment's declared inputs must reproduce its full profile."""
    mode = config.get("physics_mode")
    changes = config.get("physics_overrides", {})
    if type(changes) is not dict:
        raise ValueError("physics_overrides must be an object.")
    base = _base(mode, legacy_version=legacy_version)
    expected = _profile(mode, base, _normalize(mode, changes, base))
    if not same(value, expected):
        raise ValueError("Physics profile and configuration differ.")
    return expected



def validation_level(verified):
    """Classify a previously validated profile, independent of any tape label."""
    if verified["mode"] == "gameplay" and verified["parameters"]["guard_rollback"] == 0:
        return "observational"
    return "strict"
