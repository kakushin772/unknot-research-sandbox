import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from spherogram import Link

from moves import embedding, signature
from worker import example, route
from certificate import verify_step
from walk_spec import DELTA, advance, options


SIZES = (3, 5, 10, 13)


def seed_batch():
    """Serialize complete results, including coordinates, for cross-process comparison."""
    results = []
    for n in SIZES:
        initial = route("", "example", n)
        results.extend([initial, route(json.dumps(initial["pd"]), "redraw", 22)])
    # Exercise a reducible input as well as the original alternating diagrams.
    curl = route(json.dumps(example(5)), "redraw", 31, {"steps": 1, "weights":{"R1+":1}})
    results.extend([curl, route(json.dumps(curl["pd"]), "redraw", 22)])
    return json.dumps(results, sort_keys=True, allow_nan=False)


class TestRouter(unittest.TestCase):
    def check_layout(self, result):
        pd, points, anchors = (result[key] for key in ("pd", "points", "anchors"))
        self.assertGreaterEqual(result["clearance"], 1.48)
        self.assertLessEqual(len(points), 146 if len(pd) <= 10 else 320 if len(pd) <= 15 else 480 if len(pd) <= 24 else 1280)
        self.assertEqual(len(anchors), len(pd))
        order = []
        for row, (under, over) in enumerate(anchors):
            for index in (under, over):
                self.assertIs(type(index), int)
                self.assertTrue(0 <= index < len(points))
            a, b = points[under], points[over]
            self.assertAlmostEqual(a[0], b[0])
            self.assertAlmostEqual(a[2], b[2])
            self.assertGreaterEqual(b[1] - a[1], 1.60)
            order.extend([(under, row, 0), (over, row, 1)])
        self.assertEqual(len({index for index, _, _ in order}), 2 * len(pd))
        self.assertEqual([(row, side) for _, row, side in sorted(order)],
                         [(row, port % 2) for (row, port), _ in embedding(pd)[1]])

    def test_two_strand_construction(self):
        for n in (3, 5, 13):
            pd = example(n)
            braid = list(map(list, Link(braid_closure=[1] * n).PD_code()))
            self.assertEqual(len(pd), n)
            self.assertEqual(signature(pd), signature(braid))
            self.assertNotEqual(signature(pd), signature([[a,d,c,b] for a,b,c,d in pd]))

    def test_import_and_redraw(self):
        for n in SIZES:
            pd = example(n)
            raw = json.dumps(pd)
            result = route(raw, "import", 0)
            self.assertEqual(result, route("", "example", n))
            self.assertEqual(result["pd"], pd)
            self.assertIsNone(result["seed"])
            self.check_layout(result)
            signs = [c.sign for c in Link(pd).crossings]
            variants = set()
            state = random.getstate()
            for seed in (0, 1, 2, 22, 2**32 - 1):
                with self.subTest(n=n, seed=seed):
                    alt = route(raw, "redraw", seed)
                    self.assertEqual(random.getstate(), state)
                    self.assertEqual(alt["seed"], seed)
                    self.assertTrue(alt["moves"])
                    self.assertEqual(len(alt["certificate"]), 4)
                    current, ids, cursor = pd, list(range(n)), n
                    for item in alt["certificate"]:
                        verify_step(current, item["pd"], item["move"], item["survivors"])
                        current = item["pd"]
                        ids, cursor = advance(ids, cursor, item["survivors"], len(current))
                    self.assertEqual((current, ids, cursor), (alt["pd"], alt["row_ids"], alt["next_id"]))
                    delta = sum(DELTA[m] for m in alt["moves"])
                    self.assertEqual(len(alt["pd"]), n + delta)
                    for c, i in zip(Link(alt["pd"]).crossings, ids):
                        if i < n:
                            self.assertEqual(c.sign, signs[i])
                    self.assertNotEqual(signature(pd), signature(alt["pd"]))
                    self.check_layout(alt)
                    variants.add(signature(alt["pd"]))
            self.assertGreater(len(variants), 1)

    def test_reductions_and_bounds(self):
        for pd in ([], example(3), example(5)):
            for kind in ("R1", "R2"):
                def only(sign):
                    return {"steps":1, "weights":{kind+sign:1}}
                plus = route(json.dumps(pd), "redraw", 31, only("+"))
                self.assertEqual(plus["moves"], [kind+"+"])
                minus = route(json.dumps(plus["pd"]), "redraw", 22, only("-"),
                              plus["row_ids"], plus["next_id"])
                self.assertEqual(minus["moves"], [kind+"-"])
                self.assertEqual(signature(minus["pd"]), signature(pd))
                self.assertEqual(plus["next_id"], minus["next_id"])
        for spec in ({"steps": 0}, {"steps":33}, {"weights":{"R4":1}}, {"weights":{"R3":0}},
                     {"weights":{"R2+":True}}, {"attempts":49}, {"max_crossings":65},
                     {"min_crossings":4,"max_crossings":2}, {"steps":1.2}, {"unknown":1}):
            with self.assertRaises(ValueError):
                options(spec)
        with self.assertRaisesRegex(ValueError, "No distinct legal move"):
            route(json.dumps(example(24)), "redraw", 22, {"max_crossings":24, "weights":{"R2+":1}})

    def test_reproduce_in_fresh_process(self):
        actual = subprocess.check_output(
            [sys.executable, "-E", "-s", "-B", "-c", "from test_router import seed_batch; print(seed_batch())"],
            cwd=Path(__file__).parent, text=True, timeout=40)
        self.assertEqual(actual.strip(), seed_batch())

    def test_noncanonical_pd(self):
        for n in SIZES:
            pd = example(n)
            for rows in (pd[::-1], [[a,d,c,b] for a,b,c,d in pd],
                         [row[2:] + row[:2] for row in pd],
                         [[2**53 - 1 - x for x in row] for row in pd]):
                with self.subTest(n=n, first=rows[0]):
                    result = route(json.dumps(rows), "import", 0)
                    self.assertEqual(result["pd"], rows)
                    self.check_layout(result)

    def test_bad_and_oversized(self):
        for invalid in ("[[1,2,3,4]]", "[[0,1,0,1]]", "not a diagram",
                        "[[0,0,1,1],[2,2,3,3]]", "[[0,1,2,3],[1,3,0,2]]",
                        "[[0,0,1,true]]", "[[0,0,1,1.0]]", "[[-1,-1,0,0]]",
                        "[[[[", "[" * 2000, " " * 16385 + json.dumps(example(3)),
                        json.dumps([[2**53 + x for x in row] for row in example(3)]),
                        json.dumps(Link(braid_closure=[1] * 65).PD_code())):
            with self.subTest(input=invalid[:48]), self.assertRaises(ValueError):
                route(invalid, "import", 0)
        with self.assertRaises(ValueError):
            route(json.dumps(example(3)), "unknown", 0)
        for seed in (-1, 2**32, 1.0, True, "1", None):
            with self.subTest(seed=seed), self.assertRaisesRegex(ValueError, "seed"):
                route(json.dumps(example(3)), "redraw", seed)

    def test_pd_syntax(self):
        pd = [[v+1 for v in row] for row in example(5)]
        text = "PD[" + ",".join("X"+json.dumps(row) for row in pd) + "]"
        self.assertEqual(route(text, "import", 0)["pd"], pd)
