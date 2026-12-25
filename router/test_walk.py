"""Metamorphic checks on genuine Spherogram steps and persisted evidence."""
from copy import deepcopy
import json
from pathlib import Path
from random import Random
import subprocess
import sys
import unittest

from moves import read_link, signature
from protocol import audit_walk, configuration
from walk import _pairs, locations, perform, redraw
from walk_spec import options
from worker import example, route


def draw(pd, move, seed=5):
    return route(json.dumps(pd), "redraw", seed, {"steps": 1, "weights": {move: 1}})


class WalkTests(unittest.TestCase):
    def test_three_round_trips(self):
        for family in ("R1", "R2"):
            for pd in ([], example(3), example(13)):
                plus = draw(pd, family+"+")
                minus = draw(plus["pd"], family+"-")
                self.assertEqual(signature(minus["pd"]), signature(pd))
        a = draw(example(3), "R2+")["pd"]
        b = draw(a, "R3")["pd"]
        c = draw(b, "R3")["pd"]
        self.assertNotEqual(signature(a), signature(b))
        self.assertEqual(signature(a), signature(c))

    def test_target_is_exact(self):
        # The combined RI/II primitive sometimes prefers a nearby curl or
        # a different bigon. The wrapper must reject the wrong deletion.
        base = read_link(draw(example(3), "R2+")["pd"])
        ok = 0
        for site in locations(base, "R2-"):
            result = perform(base, "R2-", site)
            if result is not None:
                self.assertEqual({i for i, j in enumerate(result[1]) if j is None}, set(site))
                ok += 1
        self.assertGreater(ok, 0)

    def test_long_walk_and_evidence(self):
        config = configuration(json.loads((Path(__file__).resolve().parents[1]/"walk.json").read_text()))
        source = example(config["example"])
        r = route(json.dumps(source), "redraw", config["seed"], config["walk"])
        r.update(config=config, source_pd=source)
        audit_walk(r)
        self.assertEqual(len(r["certificate"]), 32)
        self.assertEqual(set(r["moves"]), {"R1+", "R1-", "R2+", "R2-", "R3"})
        seen = {signature(source)}
        for step in r["certificate"]:
            sig = signature(step["pd"])
            self.assertNotIn(sig, seen)
            seen.add(sig)
        for path, value in [(("row_ids",0),999), (("next_id",),0), (("moves",0),"R4"),
                            (("certificate",1,"survivors",0),99), (("attempt",),0),
                            (("certificate",0,"move"),"R2-"), (("certificate",2,"pd",0,0),999)]:
            bad = deepcopy(r)
            target = bad
            for k in path[:-1]:
                target = target[k]
            target[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit_walk(bad)

    def test_cross_process_32(self):
        code = ("import json; from worker import route,example; "
                "print(json.dumps(route(json.dumps(example(3)),'redraw',22,{'steps':32}),sort_keys=True))")
        result = subprocess.check_output([sys.executable,"-B","-E","-s","-c",code],
                                         cwd=Path(__file__).parent, text=True, timeout=45)
        self.assertEqual(result.strip(), json.dumps(
            route(json.dumps(example(3)), "redraw", 22, {"steps":32}), sort_keys=True))

    def test_constraints_do_not_fall_back(self):
        for cfg in ({"steps":2,"max_crossings":4,"weights":{"R1+":1}},
                    {"steps":1,"weights":{"R3":1}}, {"min_crossings":6},
                    {"steps":1,"weights":{"R1-":1}}, {"steps":1,"weights":{"R2-":1}}):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                route(json.dumps(example(3)), "redraw", 22, cfg)

    def test_large_same_face_sampler(self):
        for size in (25, 32, 63, 64):
            with self.subTest(size=size):
                base = read_link(example(size))
                expected = locations(base, "R2+")
                actual = list(_pairs(base, Random(42)))
                self.assertEqual(len(actual), len(expected))
                self.assertEqual(set(actual), set(expected))
                self.assertEqual(actual, list(_pairs(base, Random(42))))

    def test_large_reproducible_certificates(self):
        for size in (25, 48, 63):
            with self.subTest(size=size):
                source = example(size)
                cfg = configuration({"protocol": "free-mode/1", "example": size,
                                     "redraw": True, "seed": 22, "actions": []})
                result = redraw(source, 22)
                self.assertEqual(result, redraw(source, 22, cfg["walk"]))
                audit_walk(dict(result, config=cfg, source_pd=source))
                self.assertEqual(len(result["certificate"]), 4)
                self.assertTrue(all(len(step["pd"]) <= 64 for step in result["certificate"]))
                self.assertNotEqual(signature(source), signature(result["pd"]))

    def test_no_silent_growth_or_truncated_path(self):
        self.assertEqual(options()["max_crossings"], 64)
        self.assertEqual(options({"max_crossings": 24})["max_crossings"], 24)
        for limit in (24, 64):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "No distinct legal move"):
                redraw(example(limit), 22, {"max_crossings": limit, "weights": {"R2+": 1}})
        with self.assertRaisesRegex(ValueError, "No distinct legal move"):
            redraw(example(64), 22)
        # An RII insertion would consume the entire budget on step one.
        # The two RI insertions are the only allowed full length path.
        result = redraw(example(62), 22, {"steps": 2, "weights": {"R1+": 1, "R2+": 10000}})
        self.assertEqual(result["moves"], ["R1+", "R1+"])
        self.assertEqual(len(result["pd"]), 64)

    def test_invalid_walk_limits_and_ids(self):
        for settings in ({"max_crossings": 65}, {"min_crossings": 65}, {"max_crossings": True},
                         {"weights": {"R1+": float("nan")}}, {"weights": {"R3": float("inf")}}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                options(settings)
        for ids, cursor in ((None, 0), ([], -1), ([], 2**53), ([], True)):
            with self.subTest(cursor=cursor), self.assertRaises(ValueError):
                redraw([], 22, ids=ids, next_id=cursor)
        with self.assertRaises(ValueError):
            redraw(example(25), 22, {"max_crossings": 24})
        with self.assertRaises(ValueError):
            redraw(example(25), True)
