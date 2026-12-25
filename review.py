"""One local acceptance pass. Uses the public Windows entry point every time."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from start import check_space

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".godot"
RUN = CACHE / "run.json"
CMD = ROOT / "Play Free Mode Sandbox.cmd"


def launch(*args):
    check_space()
    env = dict(os.environ, KNOT_PYTHON=sys.executable)
    env.pop("KNOT_CHECK_FILE", None)
    subprocess.run([str(CMD), *args], cwd=ROOT, env=env, check=True)


def expect(condition, message):
    if not condition:
        raise SystemExit(message)


def episode(cfg, verify=True):
    (CACHE / "trial.json").write_text(json.dumps(cfg), encoding="utf8")
    launch("--run", ".godot/trial.json")
    result = json.loads(RUN.read_text(encoding="utf8"))
    if verify:
        launch("--verify", ".godot/run.json")
    return result


def one(pd, move, seed=5):
    result = episode(dict(protocol="free-mode/1", physics_mode="research", pd=json.dumps(pd), seed=seed, redraw=True,
                          walk={"steps":1, "weights":{move:1}}, actions=[{"op":"wait","ticks":5}]))
    expect(result["moves"] == [move], "Expected the requested exact move.")
    print("MOVE", move, len(pd), "to", len(result["pd"]), flush=True)
    return result["pd"]


def round_trips(trefoil):
    # Synthesize every input in this run. A circle is the empty single-knot PD.
    sys.path.insert(0, str(ROOT / "router"))
    from moves import signature
    for source in ([], trefoil):
        for family in ("R1", "R2"):
            plus = one(source, family+"+")
            minus = one(plus, family+"-")
            expect(signature(minus) == signature(source), "Reduction did not restore the signed diagram.")
            if source and family == "R2":
                slide = one(plus, "R3")
                inverse = one(slide, "R3")
                expect(signature(inverse) == signature(plus), "R3 round trip failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", action="store_true", help="Also render replay, viewport tests and live FPS.")
    parser.add_argument("--stress", action="store_true", help="Test every large fixture and 36 seeded walks.")
    parser.add_argument("--survey", action="store_true", help="Exercise 128 seeded physical walk endpoints.")
    args = parser.parse_args()
    check_space()
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "router"],
                   cwd=ROOT, check=True)
    launch("--check")
    launch("--run", "example.json")
    trace = json.loads(RUN.read_text(encoding="utf8"))
    expect([step["ok"] for step in trace["steps"]] == [True, True, True, False],
           "Expected a confirmed swap, visible drag, wait and rejected target in example.json.")
    expect(trace["metrics"]["swaps"] == 1, "Bad swap budget.")
    launch("--verify", ".godot/run.json")
    if args.window:
        launch("--replay", ".godot/run.json")

    for size in (5, 10, 13, *range(16,25)):
        # Request the same four fixture actions on larger diagrams.
        cfg = dict(trace["config"], example=size)
        if size >= 17 and size % 2:
            # Body 5 is occluded on these annular projections after Swap.
            cfg["actions"] = [dict(a, body=7) if a["op"] == "drag" else a for a in cfg["actions"]]
        result = episode(cfg, verify=False)
        flags = [s["ok"] for s in result["steps"]]
        print("ACTIONS", size, flags, [s["reason"] for s in result["steps"]], flush=True)
        expect(flags == [True, True, True, False] and result["metrics"]["swaps"] == 1,
               "Unexpected fixture action result.")
        launch("--verify", ".godot/run.json")

    for size in (3, 5, 10, 13):
        cfg = dict(protocol="free-mode/1", physics_mode="research", seed=22, redraw=True, example=size, rest=5,
                   actions=[dict(op="wait", ticks=30), dict(op="swap", id=999)])
        if size == 3:
            del cfg["example"]
            cfg["pd"] = "PD[" + ",".join("X" + json.dumps(row) for row in trace["pd"]) + "]"
        (CACHE / "trial.json").write_text(json.dumps(cfg), encoding="utf8")
        launch("--run", ".godot/trial.json")
        result = json.loads(RUN.read_text(encoding="utf8"))
        expect(len(result["source_pd"]) == size and result["moves"]
               and result["source_pd"] != result["pd"] and result["metrics"]["swaps"] == 0
               and [s["ok"] for s in result["steps"]] == [True, False], "Unexpected redraw trial.")
        launch("--verify", ".godot/run.json")
    round_trips(trace["pd"])
    for name in ("walk.json", "walk24.json", "walk64.json"):
        cfg = json.loads((ROOT / name).read_text(encoding="utf8"))
        result = episode(cfg)
        print("CERTIFIED", name, len(result["moves"]), "steps to", len(result["pd"]),
              [s["reason"] for s in result["steps"]], flush=True)
        expected = [True, True, True]
        if name == "walk64.json":
            expected = [True, False, True, True]
            expect(len(result["pd"]) == 64 and "hidden" in result["steps"][1]["reason"],
                   "Expected 64 rows and an occluded body after Swap.")
        expect([s["ok"] for s in result["steps"]] == expected and result["metrics"]["swaps"] == 1,
               "Walk endpoint did not support both actions.")
    if args.stress:
        launch("--stress")
    if args.survey:
        launch("--walk-check")
    if args.window:
        launch("--check-window")
        launch("--benchmark")
    print("Review passed", "with rendering" if args.window else "headless")


if __name__ == "__main__":
    main()
