"""Policy-free input, timing and replay checks with hand-built states."""
from copy import deepcopy
from hashlib import sha256
import json
import os
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import profiles
import protocol
import recording
import start
from router.test_observer import experiment


def sample():
    trace = experiment()
    trace.update(schema=protocol.SCHEMA, engine="4.3", physics="JoltPhysicsServer3D", hz=60,
                 source_pd=trace["pd"], moves=[], runtime={"fixture": 1})
    trace["config"] = protocol.configuration(dict(protocol=protocol.SCHEMA,
        pd=str(trace["pd"]), seed=22, actions=trace["config"]["actions"], physics_mode="research"))
    trace["physics_profile"] = profiles.profile("research")
    trace["metrics"].update(simulation_s=0.8, wall_ms=123)
    for state in [trace["initial"], trace["steps"][0]["state"]]:
        state.update(guard_rejections=0, pixels_per_unit=10,
                     available={"drag":[2], "swap":[0, 1], "wait":True})
    return trace


class TestProtocol(TestCase):
    def test_parse(self):
        cfg = protocol.read_json(protocol.ROOT / "example.json", 65536)
        cfg.pop("physics_mode", None)
        self.assertEqual(dict(cfg, physics_mode="gameplay"), protocol.configuration(cfg))
        self.assertEqual(protocol.configuration(dict(cfg, actions=[]))["actions"], [])
        for patch_data in (dict(physics_mode=True), dict(physics_mode="other"),
                           dict(seed=True), dict(example=11), dict(seed=-1), dict(redraw=1),
                           dict(rest=-1), dict(extra=None), dict(pd="[]"), dict(protocol="v0"),
                           dict(actions=[{"op":"clear"}]), dict(actions=[{"op":"swap", "id":-1}]),
                           dict(actions=[{"op":"wait", "ticks":1.5}]),
                           dict(actions=[{"op":"drag","body":0,"ticks":1,"delta":[0,float("nan")]}]),
                           dict(actions=cfg["actions"]*17)):
            with self.subTest(data=patch_data), self.assertRaises(ValueError):
                protocol.configuration(dict(cfg, **patch_data))
        with patch.object(Path, "read_text", return_value='{"x":1,"x":2}'):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                protocol.read_json(protocol.ROOT / "example.json", 65536)

    def test_profile_hash_and_godot_numbers(self):
        params = {"z": 1, "b": [True, {"label": "x", "drag": 1.0}]}
        source = json.dumps({"research": params, "gameplay": params})
        with patch.object(Path, "read_text", return_value=source):
            value = profiles.profile("research")
            body = {"mode": "research", "parameters": params}
            raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            self.assertEqual(value["sha256"], sha256(raw).hexdigest())
            self.assertNotEqual(value["sha256"], profiles.profile("gameplay")["sha256"])
            value["parameters"]["z"] = 1.0
            value["parameters"]["b"][1]["drag"] = 1
            profiles.validate(value, "research")
            value["parameters"]["z"] = True
            with self.assertRaises(ValueError):
                profiles.validate(value, "research")
        for invalid in ('{"research":{},"gameplay":{}}',
                        '{"research":{"a":1},"gameplay":{"x":1,"x":1}}',
                        '{"research":{"a":1},"gameplay":{"x":NaN}}'):
            with self.subTest(source=invalid), patch.object(Path, "read_text", return_value=invalid):
                with self.assertRaises(ValueError):
                    profiles.profiles()

    def test_sparse_custom_and_preset_roundtrip(self):
        cfg = sample()["config"]
        baseline = profiles.profile("research")
        self.assertIs(baseline["custom"], False)
        defaults = {"gravity": baseline["parameters"]["gravity"]}
        for settings in ({}, defaults, {"mass": 1.0000000000000002}):
            self.assertEqual(protocol.configuration(dict(cfg, physics_overrides=settings)), cfg)
            self.assertEqual(profiles.profile("research", settings), baseline)
        self.assertEqual(profiles.profile("research", {"linear_damp": -0.0}),
                         profiles.profile("research", {"linear_damp": 0.0}))
        values = dict(defaults, mass=1.25, pin_positions=5.0)
        custom = profiles.profile("research", values)
        changes = {"mass": 1.25, "pin_positions": 5}
        self.assertIs(custom["custom"], True)
        self.assertIs(type(custom["parameters"]["pin_positions"]), int)
        self.assertEqual(profiles.overrides(custom), changes)
        self.assertEqual(protocol.configuration(dict(cfg, physics_overrides=values)),
                         dict(cfg, physics_overrides=changes))
        self.assertNotEqual(custom["sha256"], baseline["sha256"])
        custom["parameters"]["mass"] += 1e-15
        profiles.validate(custom, "research")
        for field, value in (("custom", False), ("custom", 1), ("sha256", baseline["sha256"]),
                             ("parameters", baseline["parameters"])):
            with self.subTest(field=field), self.assertRaises(ValueError):
                profiles.validate(dict(custom, **{field: value}), "research")

    def test_schema_bounds_and_types(self):
        schema = json.loads(profiles.SCHEMA_FILE.read_text(encoding="utf-8-sig"))
        for mode, rules in schema.items():
            defaults = profiles.profile(mode)["parameters"]
            self.assertEqual(profiles.normalize(mode, {k: defaults[k] for k in rules}), {})
            for key, rule in rules.items():
                with self.subTest(mode=mode, key=key):
                    for value in (rule["min"], rule["max"]):
                        item = profiles.profile(mode, {key: value})
                        self.assertEqual(profiles.profile(mode, profiles.overrides(item)), item)
                    for value in (rule["min"] - 0.01, rule["max"] + 0.01, True):
                        with self.assertRaises(ValueError):
                            profiles.profile(mode, {key: value})
        cfg = sample()["config"]
        for bad in (None, [], "custom", {"mass": False}, {"mass": "1"}, {"mass": float("inf")},
                    {"gravity": float("nan")}, {"threaded": 1}, {"unknown": 3},
                    {"pin_positions": 2.5}, {"drag_acceleration": 100}):
            with self.subTest(settings=bad), self.assertRaises(ValueError):
                protocol.configuration(dict(cfg, physics_overrides=bad))

    def test_custom_trace_requires_matching_input(self):
        trace = sample()
        trace["config"]["physics_overrides"] = {"mass": 1.2}
        with self.assertRaises(ValueError):
            protocol.audit(trace)
        trace["physics_profile"] = profiles.profile("research", {"mass": 1.2})
        protocol.audit(trace)
        with self.assertRaises(ValueError):
            protocol.compare(sample(), trace)
        trace["config"]["physics_overrides"]["mass"] = 1.4
        with self.assertRaises(ValueError):
            protocol.audit(trace)

    def test_physics_identity(self):
        for bad in (None, {}, profiles.profile("gameplay"),
                    dict(profiles.profile("research"), sha256="0"*64),
                    dict(profiles.profile("research"), parameters={"changed": 1})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                protocol.audit(dict(sample(), physics_profile=bad))
        left = sample()
        right = deepcopy(left)
        right["config"]["physics_mode"] = "gameplay"
        right["physics_profile"] = profiles.profile("gameplay")
        with self.assertRaises(ValueError):
            protocol.compare(left, right)

    def test_launcher_presets(self):
        for argv, preset in (([], "gameplay"), (["--mode", "research"], "research"),
                             (["--record-check"], "research"),
                             (["--mode", "gameplay", "--record-check"], "gameplay"),
                             (["--mode", "research", "--benchmark"], "research")):
            self.assertEqual(start.launch_options(argv)[1], preset)
        for cmd in ("--check", "--check-window", "--benchmark", "--record-check", "--walk-check", "--stress"):
            self.assertEqual(start.launch_options([cmd]), ([cmd], "research"))
            explicit = "research" if cmd in ("--walk-check", "--stress") else "gameplay"
            self.assertEqual(start.launch_options(["--mode", "gameplay", cmd]), ([cmd], explicit))
        for argv in (["--mode"], ["--mode", "fast"]):
            with self.assertRaises(ValueError):
                start.launch_options(argv)

    def launch(self, argv, trace=None, meta=None, expected=None):
        # No game process, disk recordings, Jolt archive or engine required.
        with TemporaryDirectory() as folder, patch.object(start, "prepare", return_value=("mock", Path(folder))), \
                patch("boot_profile.boot", return_value=7) as boot, patch.object(sys, "path", sys.path[:]), \
                patch.object(protocol, "runtime", return_value={"fixture": 1}), \
                patch.object(protocol, "read_json", return_value=trace), \
                patch.object(recording, "metadata", return_value=meta), \
                patch.object(recording, "replay_chain", return_value=[argv[-1]]), \
                patch.object(sys, "argv", ["start.py", *argv]):
            self.assertEqual(start.main(), 7)
            env = boot.call_args.kwargs["env"]
            presets = profiles.profiles()
            if expected:
                presets[expected["mode"]] = expected
            self.assertEqual(json.loads(env["KNOT_PROFILES"]), presets)
            return env

    def test_explicit_run_mode(self):
        cfg = sample()["config"]
        unlabelled = {k: v for k, v in cfg.items() if k != "physics_mode"}
        run = ["--run", "experiment.json"]
        self.assertEqual(self.launch(run, trace=unlabelled)["KNOT_MODE"], "gameplay")
        for mode, other in (("gameplay", "research"), ("research", "gameplay")):
            argv = ["--mode", mode, *run]
            for data in (unlabelled, dict(cfg, physics_mode=mode)):
                env = self.launch(argv, trace=data)
                self.assertEqual(env["KNOT_MODE"], mode)
            with patch.object(sys, "argv", ["start.py", *argv]), patch.object(sys, "path", sys.path[:]), \
                    patch.object(protocol, "read_json", return_value=dict(cfg, physics_mode=other)), \
                    patch.object(start, "prepare") as prepare, patch("boot_profile.boot") as boot:
                with self.assertRaisesRegex(ValueError, "--mode conflicts with physics_mode"):
                    start.main()
                prepare.assert_not_called()
                boot.assert_not_called()
        external = dict(physics_mode="gameplay", physics_overrides={"mass": 1.25})
        with patch("config_store.read_config", return_value=external):
            env = self.launch(["--physics", "preset.json", *run], trace=cfg,
                              expected=profiles.profile("gameplay", external["physics_overrides"]))
            self.assertEqual(env["KNOT_MODE"], "gameplay")

    def test_launcher_uses_experiment_mode(self):
        trace = sample()
        for flag, data in (("--run", trace["config"]), ("--verify", trace), ("--replay", trace)):
            with self.subTest(flag=flag):
                env = self.launch([flag, "experiment.json"], trace=data)
                self.assertEqual(env["KNOT_MODE"], "research")

        for flag in ("--verify", "--replay"):
            env = self.launch(["--mode", "gameplay", flag, "old.json"], trace=trace)
            self.assertEqual(env["KNOT_MODE"], "research")

        trace["config"]["physics_overrides"] = {"mass": 1.25}
        trace["physics_profile"] = profiles.profile("research", {"mass": 1.25})
        for flag, data in (("--run", trace["config"]), ("--verify", trace)):
            with self.subTest(flag=flag):
                self.launch([flag, "custom.json"], trace=data, expected=trace["physics_profile"])

    def test_launcher_uses_recording_mode_and_blocks_legacy_reruns(self):
        meta = dict(legacy=True, physics_mode="research", initial=True, end_reason="stop",
                    source="player", runtime={"fixture": 1})
        self.assertEqual(self.launch(["--mode", "gameplay", "--watch", "old"], meta=meta)["KNOT_MODE"], "research")
        with self.assertRaisesRegex(ValueError, "R5"):
            self.launch(["--resimulate", "old"], meta=meta)
        changes = {"gravity": 13.5}
        custom = profiles.profile("research", changes)
        meta.update(legacy=False, physics_profile=custom)
        env = self.launch(["--resimulate", "current"], meta=meta, expected=custom)
        self.assertEqual((env["KNOT_MODE"], env["KNOT_TAPE"]), ("research", "current"))
        self.assertEqual(env["KNOT_TAPE_CHAIN"], "current")
        config = dict(sample()["config"], physics_overrides=changes)
        meta.update(source="agent", config_json=json.dumps(config))
        with patch.dict(os.environ, {"KNOT_TAPE_CHAIN": "stale"}):
            env = self.launch(["--resimulate", "agent"], meta=meta, expected=custom)
        self.assertNotIn("KNOT_TAPE_CHAIN", env)
        self.assertEqual((env["KNOT_MODE"], env["KNOT_ARCHIVE"]), ("research", "1"))

    def test_replay(self):
        a = sample()
        b = deepcopy(a)
        b["metrics"]["wall_ms"] = 1
        self.assertEqual(protocol.compare(a, b), 0)
        for state in (b["initial"], b["steps"][0]["state"]):
            for point in state["bodies"]:
                point[2] += 0.01
        self.assertAlmostEqual(protocol.compare(a, b), 0.01)
        for point in b["initial"]["bodies"]:
            point[2] += 0.02
        with self.assertRaisesRegex(ValueError, "drift"):
            protocol.compare(a, b)

    def test_forgery(self):
        a = sample()
        for path, value in [(("engine",), "4.2"), (("config","seed"), 42),
                            (("metrics","simulation_s"), 99), (("initial","available","swap"), [8]),
                            (("initial","available","drag"), []), (("steps",0,"reason"), "other"),
                            (("initial","guard_rejections"), 1), (("metrics","swaps"), 9)]:
            b = deepcopy(a)
            obj = b
            for k in path[:-1]:
                obj = obj[k]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                protocol.compare(a, b)
