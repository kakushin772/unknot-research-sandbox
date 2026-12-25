"""Synthetic single-parameter interventions through the Windows game launcher."""
from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from math import dist
from subprocess import CalledProcessError

from dual_review import CACHE, MODES, launch, max_error, trial
import profiles
import protocol
from protocol import require
import recording
from review_recordings import ROOT, invoke


INPUT = {"protocol": protocol.SCHEMA, "example": 3, "seed": 22,
         "actions": [{"op": "drag", "body": 5, "delta": [4, 2], "ticks": 40},
                     {"op": "wait", "ticks": 30}]}
CHANGES = {"drag_speed": 3.0, "gravity": 6.0, "pin_positions": 28, "pin_velocities": 14,
           "world_position_iterations": 12, "world_velocity_iterations": 6,
           "radius": 0.73, "spacing_scale": 1.02}


def rejected(mode, overrides):
    """Require rejection by the CLI, not a crash, missing runtime or failed simulation."""
    bad = {**INPUT, "physics_mode": mode, "physics_overrides": overrides}
    path = CACHE / "custom-invalid.json"
    path.write_text(json.dumps(bad, allow_nan=False).replace('"overflow"', '1e309'), encoding="utf8")
    out = StringIO()
    try:
        with redirect_stdout(out):
            invoke("--run", str(path.relative_to(ROOT)))
    except CalledProcessError:
        log = out.getvalue()
    else:
        raise ValueError(f"Launcher accepted {bad}.")
    try:
        protocol.configuration(protocol.read_json(path, 65536))
    except ValueError as exc:
        require(f"Free Mode: {exc}" in log and "ARCHIVED " not in log and "Traceback" not in log,
                f"Unexpected CLI failure for {bad}: {log}")
        return {"physics_mode": mode, "overrides": overrides, "error": str(exc)}
    raise ValueError(f"Protocol accepted {bad} despite CLI failure: {log}")


def invalid_cases(mode):
    other = {"drag_gain": 12} if mode == "gameplay" else {"drag_acceleration": 210}
    return ({"drag_speed": -1}, {"gravity": 1_000_000}, {"pin_positions": 4.5},
            {"guard_rollback": False}, {"guard_single_flip": False}, {"continuous_cd": False},
            other, {"drag_speed": "3"}, {"gravity": True}, {"gravity": "overflow"})


def check_export(m):
    key = m["id"]
    launch("--export", key)
    folder = recording.ROOT / "exports" / key
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf8"))
    for field in ("id", "physics_profile", "physics_fingerprint", "physics_mode", "physics_custom",
                  "physics_overrides", "config",
                  "actions", "metrics", "sha256"):
        require(meta[field] == m[field], f"{key}: export changed {field}.")
    identity = {field: m[field] for field in ("physics_mode", "physics_fingerprint", "physics_custom", "legacy_version", "validation")}
    points = []
    with (folder / "frames.csv").open(encoding="utf8", newline="") as csv_file, \
            (folder / "trajectory.jsonl").open(encoding="utf8") as timeline:
        for frame, row, line in zip(recording._frames(m, check_geometry=False),
                                    csv.DictReader(csv_file), timeline, strict=True):
            require(int(row["frame"]) == frame["frame"] and all(row[k] == str(v) for k, v in identity.items()),
                    f"{key}: incorrect frame identity in CSV.")
            points.append(frame["bodies"])
            frame["bodies"] = list(map(list, frame["bodies"]))
            require(json.loads(line) == {**frame, **identity},
                    f"{key}: incorrect trajectory export at frame {frame['frame']}.")
    return points


def compare_positions(ref, points):
    """Compare shared ticks, keeping any different action durations visible."""
    errors = [max_error(a, b) for a, b in zip(ref, points)]
    return {"compared_frames": len(errors), "initial_position_delta": errors[0],
            "max_position_delta": max(errors), "frame_count_delta": len(points)-len(ref),
            "max_drag_body_delta": max(dist(a[5], b[5]) for a, b in zip(ref, points))}


def run_mode(mode, runtime, ids):
    preset = profiles.profile(mode)
    results = {}
    for label in ("baseline", *CHANGES, "restored"):
        overrides = {label: CHANGES[label]} if label in CHANGES else {}
        data = {**INPUT, "physics_mode": mode}
        if overrides:
            data["physics_overrides"] = overrides
        cfg = protocol.configuration(data)
        expected = profiles.profile(mode, overrides) if overrides else preset
        require(expected["parameters"] == {**preset["parameters"], **overrides},
                f"{mode}/{label}: profile changed another parameter.")
        # trial runs --run and --resimulate, independently validating both tapes.
        result, _, m = trial(cfg)
        copy = recording.metadata(result["rerun_id"])
        for tape in (m, copy):
            key = tape["id"]
            require(key not in ids and tape["runtime"] == runtime, f"{key}: inconsistent provenance.")
            ids.add(key)
            profile = tape["physics_profile"]
            require(profiles.same(profile, expected) and profile["custom"] is bool(overrides)
                    and tape["physics_custom"] is bool(overrides) and tape["physics_overrides"] == overrides
                    and tape["physics_mode"] == mode and tape["physics_fingerprint"] == expected["sha256"]
                    and tape["config"].get("physics_overrides", {}) == overrides,
                    f"{key}: incorrect effective profile or overrides.")
        points = check_export(m)
        require(result["drag"]["held_ticks"] > 0, f"{mode}/{label}: no actual drag: {m['actions']}")
        if label == "baseline":
            baseline, ref = m, points
        for field in ("pd", "anchors", "body_count", "row_ids", "hz", "engine", "warmup"):
            require(m[field] == baseline[field], f"{mode}/{label}: different {field}.")
        delta = compare_positions(ref, points)
        if overrides:
            require(m["physics_fingerprint"] != baseline["physics_fingerprint"]
                    and delta["max_position_delta"] > 0, f"{mode}/{label}: no physical change.")
        else:
            require(m["sha256"]["frames.bin"] == baseline["sha256"]["frames.bin"]
                    == copy["sha256"]["frames.bin"] and m["actions"] == baseline["actions"]
                    and m["metrics"] == baseline["metrics"], f"{mode}/{label}: preset did not reproduce.")
        outcomes = [(a["ok"], a["reason"]) for a in m["actions"]]
        result.update(delta, overrides=overrides, frames_sha256=m["sha256"]["frames.bin"],
                      same_outcomes_as_baseline=outcomes == [(a["ok"], a["reason"]) for a in baseline["actions"]])
        results[label] = result
        print(f"{mode}/{label} max_delta={delta['max_position_delta']:.8g} "
              f"replay={result['replay_max_position_error']:.8g} actions={outcomes}", flush=True)
    return results


def main():
    CACHE.mkdir(exist_ok=True)
    runtime = protocol.runtime()
    ids = set()
    report = {"schema": "custom-physics/1", "runtime": runtime, "input": INPUT,
              "modes": {mode: run_mode(mode, runtime, ids) for mode in MODES}}
    report["paired_outcomes"] = {}
    for label in report["modes"]["gameplay"]:
        outcomes = {}
        for mode in MODES:
            steps = report["modes"][mode][label]["actions"]
            require([s["request"] for s in steps] == INPUT["actions"], f"{mode}/{label}: changed input.")
            outcomes[mode] = [[s["ok"], s["reason"]] for s in steps]
        report["paired_outcomes"][label] = {**outcomes, "same": outcomes["gameplay"] == outcomes["research"]}
    failures = [rejected(mode, bad) for mode in MODES for bad in invalid_cases(mode)]
    failures.append(rejected("unsupported", {"gravity": 6.0}))
    report["rejections"] = failures
    dest = CACHE / "custom.json"
    dest.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(f"CUSTOM_REVIEW passed recordings={len(ids)} exports={len(ids)//2} "
          f"rejections={len(failures)} {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
