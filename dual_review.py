"""Run paired synthetic A/B trials through the launcher. See .godot/paired.json."""
from contextlib import redirect_stdout
from io import StringIO
import json
from math import dist

import protocol
from protocol import require
import recording
from review_recordings import ROOT, invoke

CACHE = ROOT / ".godot"
MODES = ("gameplay", "research")


def cases():
    for n in (3, 5, 10, 13):
        yield f"example-{n}", {
            "example": n, "seed": 22,
            "actions": [{"op": "drag", "body": 5, "delta": [1.8, 0.6], "ticks": 30},
                        {"op": "wait", "ticks": 30}, {"op": "swap", "id": 0},
                        {"op": "wait", "ticks": 30}, {"op": "swap", "id": 999}]}
    yield "circle", {"pd": "[]", "seed": 22, "actions": [{"op": "wait", "ticks": 40}]}
    yield "walk-3", {"example": 3, "seed": 7, "redraw": True, "walk": {"steps": 4},
                     "actions": [{"op": "wait", "ticks": 40}]}


def launch(*args):
    log = StringIO()
    try:
        with redirect_stdout(log):
            return invoke(*args)
    except Exception as exc:
        raise RuntimeError(f"Launcher failed for {args}\n{log.getvalue()}") from exc


def marker(lines, name, size):
    rows = [line.split()[1:] for line in lines if line.startswith(name + " ")]
    require(len(rows) == 1 and len(rows[0]) == size, f"Expected one {name} marker, got {rows}.")
    return rows[0]


def max_error(a, b):
    return max(dist(p, q) for p, q in zip(a, b, strict=True))


def drag_metrics(frames, actions, events, available):
    if actions[0]["op"] != "drag":
        return None
    body = actions[0]["request"]["body"]
    held = [f for f in frames[:actions[0]["frame"] + 1] if f["held"] == body]
    releases = [e["frame"] for e in events if e["kind"] == "input" and e["op"] == "release"]
    require(len(releases) <= 1 and (not releases or releases[0] <= actions[0]["frame"]),
            "Unexpected release timing.")
    require(not actions[0]["ok"] or (held and releases), "Successful drag lacks a hold or release.")
    report = {"body": body, "initially_grabbable": body in available, "held_ticks": len(held),
              "release_frame": releases[0] if releases else None, "wait_end_frame": actions[1]["frame"],
              "max_lift": None, "max_planar_displacement": None, "rebound": None,
              "rebound_xy": None, "release_delta_z": None}
    # An occluded pick or guard abort must not become a measured zero rebound.
    if held:
        start = frames[0]["bodies"][body]
        points = [start] + [f["bodies"][body] for f in held]
        report["max_lift"] = max(p[2] - start[2] for p in points)
        report["max_planar_displacement"] = max(dist(p[:2], start[:2]) for p in points)
        if releases:
            a = frames[releases[0]]["bodies"][body]
            b = frames[actions[1]["frame"]]["bodies"][body]
            report.update(rebound=dist(a, b), rebound_xy=dist(a[:2], b[:2]), release_delta_z=b[2]-a[2])
    return report


def trial(cfg):
    path = CACHE / "paired-input.json"
    path.write_text(json.dumps(cfg, allow_nan=False), encoding="utf8")
    key, = marker(launch("--run", str(path.relative_to(ROOT))), "ARCHIVED", 1)
    trace = protocol.read_json(CACHE / "run.json", 16 * 1024**2)
    m = recording.metadata(key)
    require(trace["recording_ids"] == [key] and m["source"] == "agent" and m["initial"]
            and trace["config"] == m["config"] == cfg and m["physics_mode"] == cfg["physics_mode"],
            f"{key}: wrong archived input or mode.")
    for field in ("runtime", "physics_profile", "pd", "anchors", "row_ids", "certificate"):
        require(trace[field] == m[field], f"{key}: trace and recording disagree on {field}.")
    events = recording.read_events(key)
    require([e["action"] for e in events if e["kind"] == "request"] == cfg["actions"],
            f"{key}: missing or reordered action requests.")
    for field in ("steps", "swaps", "completed", "ticks"):
        require(trace["metrics"][field] == m["metrics"][field], f"{key}: inconsistent {field}.")

    # The launcher runs recording.compare, including independent geometry checks
    # on both tapes. Re-read positions for unrounded error and motion metrics.
    lines = launch("--resimulate", key)
    source, copy, printed = marker(lines, "FULL_FRAME_REPLAY", 3)
    require(source == key and copy != key and marker(lines, "ARCHIVED", 1) == [copy],
            f"{key}: expected a separate verified recording.")
    rerun = recording.metadata(copy)
    frames = list(recording._frames(m, check_geometry=False))
    worst = max(max_error(a["bodies"], b["bodies"]) for a, b in zip(
        frames, recording._frames(rerun, check_geometry=False), strict=True))
    require(printed == f"max_position_error={worst:.8f}", f"{key}: replay error mismatch.")
    first, last = frames[0], frames[-1]
    steps = []
    for request, result, step in zip(cfg["actions"], m["actions"], trace["steps"], strict=True):
        require(request == result["request"] == step["action"] and result["op"] == request["op"]
                and all(result[k] == step[k] for k in ("ok", "reason")), f"{key}: lost action result.")
        endpoint = frames[result["frame"]]
        steps.append(dict(result, ticks=step["ticks"], crossings=endpoint["hit_count"],
                          swaps=endpoint["swaps"], guard_rejections=endpoint["guard_rejections"]))
    drag = drag_metrics(frames, steps, events, trace["initial"]["available"]["drag"])
    summary = {
        "physics_mode": m["physics_mode"], "profile_sha256": m["physics_fingerprint"],
        "recording_id": key, "rerun_id": copy, "replay_max_position_error": worst,
        "frame_count": len(frames), "initial_crossings": first["hit_count"],
        "final_crossings": last["hit_count"], "guard_rejections": last["guard_rejections"],
        "final_clear_ticks": last["clear_ticks"], "metrics": trace["metrics"],
        "actions": steps, "drag": drag,
        "all_body_max_lift": max(p[2]-q[2] for f in frames
                                 for p, q in zip(f["bodies"], first["bodies"])),
        "all_body_max_planar_displacement": max(dist(p[:2], q[:2]) for f in frames
                                                for p, q in zip(f["bodies"], first["bodies"]))}
    return summary, first["bodies"], m


def main():
    CACHE.mkdir(exist_ok=True)
    dest = CACHE / "paired.json"
    report = {"schema": "paired-physics/1", "runtime": protocol.runtime(), "pairs": [],
              "units": "World units. Drag maxima use the held body vs frame zero while held. "
                       "Rebound is XYZ distance from the release event to the first wait endpoint. "
                       "All-body maxima use each body's frame-zero position over the entire trial."}
    ids = set()
    for name, data in cases():
        trials, starts, tapes = {}, [], []
        for mode in MODES:
            cfg = protocol.configuration({"protocol": protocol.SCHEMA, **data, "physics_mode": mode})
            try:
                result, start, tape = trial(cfg)
            except Exception as exc:
                raise RuntimeError(f"{name}/{mode}: {exc}") from exc
            require(tape["runtime"] == report["runtime"], "Source or dependencies changed during review.")
            for key in (result["recording_id"], result["rerun_id"]):
                require(key not in ids, f"Reused recording {key}.")
                ids.add(key)
            trials[mode] = result
            starts.append(start)
            tapes.append(tape)
        a, b = tapes
        for field in ("source_pd", "seed", "pd", "row_ids", "anchors", "next_id", "certificate",
                      "attempt", "body_count", "warmup", "engine", "physics", "hz"):
            require(a[field] == b[field], f"{name}: paired inputs differ in {field}.")
        shared = {k: v for k, v in a["config"].items() if k != "physics_mode"}
        require(shared == {k: v for k, v in b["config"].items() if k != "physics_mode"},
                f"{name}: unmatched requests.")
        initial = max_error(*starts)
        report["pairs"].append({"case": name, "input": shared, "body_count": a["body_count"],
                                "moves": a["moves"], "initial_max_position_error": initial, **trials})
        print(f"{name} initial={initial:.6g}", *(
            f"{mode}: {r['initial_crossings']}->{r['final_crossings']} crossings, "
            f"swaps={r['metrics']['swaps']} complete={r['metrics']['completed']} "
            f"guards={r['guard_rejections']} actions="
            + "".join("+" if s["ok"] else "-" for s in r["actions"])
            + (" hidden/missed" if r["drag"] and not r["drag"]["initially_grabbable"] else "")
            for mode, r in trials.items()), flush=True)
    report["replay_max_position_error"] = max(
        pair[mode]["replay_max_position_error"] for pair in report["pairs"] for mode in MODES)
    dest.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(f"DUAL_REVIEW passed pairs={len(report['pairs'])} recordings={len(ids)} "
          f"replay_max_position_error={report['replay_max_position_error']:.9g} {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
