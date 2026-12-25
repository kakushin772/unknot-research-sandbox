"""Synthetic single-component PD coverage at the routing boundaries."""
from itertools import product
import json
from math import atan2, cos, dist, hypot, sin, tau
from random import Random
import unittest
from unittest.mock import patch

from spherogram import Link

from geometry import geometry
from layout import envelope, parse_pd, safe_layout
from moves import embedding
from worker import example, route


def closure(word):
    return [list(row) for row in Link(braid_closure=word).PD_code()]


def braid(n):
    if n % 2:
        return closure([1] * n)
    # When the alternating word would close into three components, replace
    # its final pair by a full twist so that the permutation is a 3-cycle.
    if n % 6 == 0:
        return closure([1, -2] * (n // 2 - 1) + [1, 1])
    return closure([1, -2] * (n // 2))


class ExtendedLayoutTests(unittest.TestCase):
    def check_layout(self, pd):
        original = [row[:] for row in pd]
        points, gap, anchors = safe_layout(pd)
        self.assertEqual(pd, original)
        limit, extent = envelope(len(pd))
        self.assertLessEqual(len(points), limit)
        self.assertGreaterEqual(gap, 1.48)
        for i, (x, h, z) in enumerate(points):
            self.assertLessEqual(max(abs(x), abs(z)), extent)
            self.assertTrue(.85 <= dist(points[i - 1], points[i]) <= 1.19)
        self.assertEqual(len(anchors), len(pd))
        self.assertEqual(len({i for pair in anchors for i in pair}), len(pd) * 2)
        # Follow the actual directed visit order on the physical chain. A
        # reversed ring, mirror rendering or swapped row must fail this check.
        _, walk = embedding(pd)
        visits = [anchors[c][j % 2] for (c, j), _ in walk]
        self.assertEqual(visits[0], 0)
        self.assertEqual(visits, sorted(visits))
        ports = [[] for _ in pd]
        for (row, incoming), (_, outgoing) in walk:
            anchor = anchors[row][incoming % 2]
            x, _, z = points[anchor]
            for step, port in ((-1, incoming), (1, outgoing)):
                a, _, b = points[(anchor + step) % len(points)]
                ports[row].append((port, a - x, b - z))
        for row, (under, over) in enumerate(anchors):
            a, b = points[under], points[over]
            self.assertAlmostEqual(a[0], b[0])
            self.assertAlmostEqual(a[2], b[2])
            self.assertGreaterEqual(b[1] - a[1], 1.6)
            # A concave bend can put a gap larger than pi between
            # successive ports. Check the full directed cyclic order.
            angles = [atan2(y, x) for _, x, y in sorted(ports[row])]
            turns = [(b - a) % tau for a, b in zip(angles, angles[1:] + angles[:1])]
            self.assertGreater(min(turns), 0)
            self.assertAlmostEqual(sum(turns), tau)

    def test_extended_braid_closures(self):
        for n in range(16, 65):
            with self.subTest(crossings=n):
                pd = braid(n)
                self.assertEqual(len(pd), n)
                self.check_layout(pd)

    def test_one_curl_on_twenty_three_crossings(self):
        source = example(23)
        result = route(json.dumps(source), "redraw", 3, {"steps": 1, "weights": {"R1+": 1}})
        self.assertEqual(result["moves"], ["R1+"])
        self.assertEqual(len(result["pd"]), 24)
        self.assertEqual(result["row_ids"], list(range(24)))
        self.check_layout(result["pd"])

    def test_long_perimeter_after_walk(self):
        for size in (47, 63):
            with self.subTest(size=size):
                result = route(json.dumps(example(size)), "redraw", 0, {"steps": 4})
                self.assertEqual(len(result["moves"]), 4)
                self.check_layout(result["pd"])

    def test_grid_matches_exhaustive_geometry(self):
        def all_pairs(points, xy):
            n = len(points)
            return ((i, range(i + 2, n)) for i in range(n))

        def measure(points, visits):
            try:
                return geometry(points, visits)
            except ValueError as error:
                return str(error)

        def compare(points, visits):
            actual = measure(points, visits)
            with patch("geometry._pair_rows", all_pairs):
                self.assertEqual(actual, measure(points, visits))
            return actual

        for n in (17, 64):
            points, gap, visits = safe_layout(braid(n))
            self.assertEqual(compare(points, visits), gap)
            self.assertEqual(compare(points, visits[1:]), "unexpected projected crossing")

        # Perturb a whole circle through negative and positive grid cells.
        # Include a seam, intentional overlap and nearly vertical link.
        rng = Random(77)
        for _ in range(6):
            x, z = rng.uniform(-2, 2), rng.uniform(-2, 2)
            circle = [(x + 12*cos(i*tau/80), rng.uniform(-.15, .15),
                       z + 12*sin(i*tau/80)) for i in range(80)]
            self.assertIsInstance(compare(circle, []), float)
        line = [(x, 0, 0) for x in range(40)] + [(x, 1, 0) for x in range(40, 0, -1)]
        self.assertIsInstance(compare(line, []), str)
        line[1] = (1e-8, 1, 0)
        self.assertIsInstance(compare(line, []), str)

    def test_reordered_mirrored_and_non_alternating(self):
        for n in (17, 22, 23, 24, 47, 63, 64):
            rows = braid(n)
            with self.subTest(crossings=n):
                self.check_layout([[a, d, c, b] for a, b, c, d in reversed(rows)])
                self.check_layout([r[1:] + r[:1] if i % 2 else r for i, r in enumerate(rows)])

    def test_crossing_free_circle(self):
        points, gap, anchors = safe_layout(parse_pd(" [] "))
        self.assertEqual((len(points), anchors), (48, []))
        self.assertAlmostEqual(gap, 16 * sin(3 * tau / 96))
        for i, (x, h, z) in enumerate(points):
            self.assertAlmostEqual(hypot(x, z), 8.0)
            self.assertEqual(h, 0.0)
            self.assertAlmostEqual(dist(points[i - 1], points[i]), 16 * sin(tau / 96))
        for raw in ("", "null", "{}", "PD[]", "[[]]"):
            with self.assertRaises(ValueError):
                parse_pd(raw)

    def test_small_curls(self):
        for n in (1, 3, 4):
            self.check_layout([[i, n + i, n + i, (i + 1) % n] for i in range(n)])
        # All 32 single-component two-crossing cases up to arc renaming.
        a = [0, 0, 1, 2]
        for b, i, j in product(([1, 2, 3, 3], [2, 1, 3, 3]), range(4), range(4)):
            self.check_layout([a[i:] + a[:i], b[j:] + b[:j]])

    def test_limits_and_multi_component(self):
        self.assertEqual(envelope(10), (146, 11.8))
        self.assertEqual(envelope(15), (320, 21.0))
        self.assertEqual(envelope(24), (480, 32.0))
        self.assertEqual(envelope(25), (1280, 80.0))
        self.assertEqual(envelope(64), (1280, 80.0))
        with self.assertRaisesRegex(ValueError, "64"):
            safe_layout(braid(65))
        with self.assertRaisesRegex(ValueError, "one closed rope"):
            safe_layout(closure([1, -2] * 12))
