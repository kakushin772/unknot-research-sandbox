"""Policy-free input, timing and replay checks with hand-built states."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch
from pathlib import Path

import protocol
from test_observer import experiment


def sample():
    trace = experiment()
    trace.update(schema=protocol.SCHEMA, engine="4.3", physics="JoltPhysicsServer3D", hz=60,
                 source_pd=trace["pd"], moves=[], runtime={"fixture": 1})
    trace["config"] = protocol.configuration(dict(protocol=protocol.SCHEMA,
        pd=str(trace["pd"]), seed=22, actions=trace["config"]["actions"]))
    trace["metrics"].update(simulation_s=0.8, wall_ms=123)
    for state in [trace["initial"], trace["steps"][0]["state"]]:
        state.update(guard_rejections=0, pixels_per_unit=10,
                     available={"drag":[2], "swap":[0, 1], "wait":True})
    return trace


class TestProtocol(TestCase):
    def test_parse(self):
        cfg = protocol.read_json(protocol.ROOT / "example.json", 65536)
        self.assertEqual(cfg, protocol.configuration(cfg))
        self.assertEqual(protocol.configuration(dict(cfg, actions=[]))["actions"], [])
        for patch_data in (dict(seed=True), dict(example=11), dict(seed=-1), dict(redraw=1),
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
