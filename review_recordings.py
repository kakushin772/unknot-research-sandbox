"""Synthetic recording acceptance. Exercise the game's Windows entry point."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import profiles
import protocol
import recording

ROOT = Path(__file__).resolve().parent
CMD = ROOT / "Play Free Mode Sandbox.cmd"


def invoke(*args, agent_clip=""):
    env = dict(os.environ, KNOT_PYTHON=sys.executable, KNOT_TEST_AGENT=agent_clip)
    result = subprocess.run([str(CMD), *args], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace", timeout=360)
    print(result.stdout, flush=True)
    result.check_returncode()
    return result.stdout.splitlines()


def expect(check, message):
    if not check:
        raise SystemExit(message)


def rerun(key):
    lines = invoke("--resimulate", key)
    matches = [line.split() for line in lines if line.startswith("FULL_FRAME_REPLAY ")]
    expect(len(matches) == 1 and matches[0][1] == key and matches[0][2] != key,
           "Expanding a recording must produce a separate, independently checked trial.")
    return matches[0][2]


def fixture(name, mode):
    data = protocol.read_json(ROOT / name, 65536)
    expect(data["physics_mode"] == "research", f"Unexpected source preset in {name}")
    data["physics_mode"] = mode
    config = protocol.configuration(data)
    if mode == "research":
        return name, config
    path = ROOT / ".godot" / f"record-check-{mode}-{name}"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
    return str(path.relative_to(ROOT)), config


def check_preset(meta, preset, *, summary=False):
    expect(not meta["legacy"] and meta["physics_custom"] is False and meta["physics_overrides"] == {}
           and meta["physics_mode"] == preset["mode"] and meta["physics_fingerprint"] == preset["sha256"]
           and (summary or profiles.same(meta["physics_profile"], preset)),
           f"Unexpected physics metadata on {meta['id']}, expected {preset['mode']} preset")


def check_export(key):
    meta = recording.metadata(key)
    path = recording.ROOT / "exports" / key
    expect((path / "metadata.json").is_file(), "UI export incomplete")
    identity = {k: meta[k] for k in ("physics_mode", "physics_fingerprint", "physics_custom", "legacy_version", "validation")}
    for filename, expected in (("events", meta["event_count"]),
                               ("bodies", meta["frame_count"] * meta["body_count"])):
        with (path / (filename + ".csv")).open(encoding="utf8", newline="") as f:
            expect(sum(1 for _ in csv.reader(f)) == expected + 1, f"Incomplete {filename} table")
    with (path / "trajectory.jsonl").open(encoding="utf8") as timeline, \
            (path / "frames.csv").open(encoding="utf8", newline="") as table:
        for i, line, row in zip(range(meta["frame_count"]), timeline, csv.DictReader(table), strict=True):
            frame = json.loads(line)
            expect(frame["frame"] == int(row["frame"]) == i and
                   all(frame[k] == v and row[k] == str(v) for k, v in identity.items()),
                   f"Incorrect exported physics identity at frame {i}")
    invoke("--export", key)
    duplicate = path.with_name(key + "-2")
    expect(duplicate.is_dir(), "Duplicate export overwrote a result")
    for folder in (path, duplicate):
        exported = json.loads((folder / "metadata.json").read_text(encoding="utf8"))
        for field in (*identity, "physics_profile", "physics_overrides", "id", "source", "sha256"):
            expect(exported[field] == meta[field], f"Export changed {field} for {key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=profiles.MODES, default="research",
                        help="physics preset for both agent and player clips (default: research)")
    mode = parser.parse_args().mode
    preset = profiles.profile(mode)
    entries, copies = [], []
    for name in ("example.json", "walk.json", "walk64.json"):
        path, config = fixture(name, mode)
        lines = invoke("--run", path)
        agent, = [line.split()[1] for line in lines if line.startswith("ARCHIVED ")]
        entries.append(agent)
        data = json.loads((ROOT / ".godot/run.json").read_text(encoding="utf8"))
        summary = recording.verify(agent)
        meta = recording.metadata(agent)
        check_preset(meta, preset)
        expect(data["config"] == config and profiles.same(meta["config"], config)
               and profiles.same(data["physics_profile"], preset), f"Incorrect {mode} trace for {name}")
        expect(data["recording_ids"] == [agent] and summary["source"] == "agent",
               "Missing agent recording")
        expect(summary["frame_count"] == data["metrics"]["ticks"] + 1,
               "Missing physics samples")
        expect([a["ok"] for a in meta["actions"]] ==
               [step["ok"] for step in data["steps"]], "Lost action outcome")
        invoke("--verify", ".godot/run.json")
        copies.append(rerun(agent))
    lines = invoke("--mode", mode, "--record-check", agent_clip=entries[-1])
    expect(any(line.startswith("AGENT_VIEW ") for line in lines), "Missing native agent playback")
    key, = [line.split()[1] for line in lines if line.startswith("PLAYER_CLIP ")]
    player = [line.split()[1] for line in lines if line.startswith("RECORDING ")]
    expect(len(set(player)) == len(player) == 5 and player[0] == key, "Expected five separate player clips")
    for label in player:
        expect(recording.verify(label)["source"] == "player", "Incorrect clip source")
        check_preset(recording.metadata(label), preset)
    idle, redraw = map(recording.metadata, player[2:4])
    expect(idle["end_reason"] == "idle" and idle["frame_count"] > 1801,
           "Invalid import should reset the live idle timer without splitting the trial")
    expect(redraw["seed"] == 7 and len(redraw["certificate"]) == 4 and redraw["end_reason"] == "change",
           "Redraw or change lost the walk evidence")
    check_export(key)
    entries.extend(player)
    copies.extend(rerun(label) for label in [key, *player[2:]])
    saved = set(entries + copies)
    catalog = {r["id"]: r for r in recording.catalog() if r["id"] in saved}
    expect(len(saved) == len(catalog) == 15, "Clips missing after repeated launches")
    for key in copies:
        check_preset(recording.metadata(key), preset)
    for entry in catalog.values():
        check_preset(entry, preset, summary=True)
    print("RECORDING_REVIEW passed", len(saved), "clips", len(copies), "full reruns", f"mode={mode}")


if __name__ == "__main__":
    main()
