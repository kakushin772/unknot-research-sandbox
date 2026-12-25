"""Synthetic recording acceptance. Exercise the game's Windows entry point."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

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


def check_export(key):
    meta = recording.metadata(key)
    path = recording.ROOT / "exports" / key
    expect((path / "metadata.json").is_file(), "UI export incomplete")
    for filename, expected in (("frames", meta["frame_count"]), ("events", meta["event_count"]),
                               ("bodies", meta["frame_count"] * meta["body_count"])):
        with (path / (filename + ".csv")).open(encoding="utf8", newline="") as f:
            expect(sum(1 for _ in csv.reader(f)) == expected + 1, f"Incomplete {filename} table")
    with (path / "trajectory.jsonl").open(encoding="utf8") as f:
        expect(sum(1 for _ in f) == meta["frame_count"], "Incomplete trajectory")
    invoke("--export", key)
    expect(path.with_name(key + "-2").is_dir(), "Duplicate export overwrote a result")


def main():
    entries, copies = [], []
    for name in ("example.json", "walk.json", "walk64.json"):
        lines = invoke("--run", name)
        agent, = [line.split()[1] for line in lines if line.startswith("ARCHIVED ")]
        entries.append(agent)
        data = json.loads((ROOT / ".godot/run.json").read_text(encoding="utf8"))
        summary = recording.verify(agent)
        expect(data["recording_ids"] == [agent] and summary["source"] == "agent",
               "Missing agent recording")
        expect(summary["frame_count"] == data["metrics"]["ticks"] + 1,
               "Missing physics samples")
        expect([a["ok"] for a in recording.metadata(agent)["actions"]] ==
               [step["ok"] for step in data["steps"]], "Lost action outcome")
        invoke("--verify", ".godot/run.json")
        copies.append(rerun(agent))
    lines = invoke("--record-check", agent_clip=entries[-1])
    key, = [line.split()[1] for line in lines if line.startswith("PLAYER_CLIP ")]
    player = [line.split()[1] for line in lines if line.startswith("RECORDING ")]
    expect(len(set(player)) == len(player) == 5 and player[0] == key, "Expected five separate player clips")
    for label in player:
        expect(recording.verify(label)["source"] == "player", "Incorrect clip source")
    idle, redraw = map(recording.metadata, player[2:4])
    expect(idle["end_reason"] == "idle" and idle["frame_count"] > 1801,
           "Invalid import should reset the live idle timer without splitting the trial")
    expect(redraw["seed"] == 7 and len(redraw["certificate"]) == 4 and redraw["end_reason"] == "change",
           "Redraw or change lost the walk evidence")
    check_export(key)
    entries.extend(player)
    copies.extend(rerun(label) for label in [key, *player[2:]])
    saved = set(entries + copies)
    expect(len(saved) == 15 and saved <= {r["id"] for r in recording.catalog()},
           "Clips missing after repeated launches")
    print("RECORDING_REVIEW passed", len(saved), "clips", len(copies), "full reruns")


if __name__ == "__main__":
    main()
