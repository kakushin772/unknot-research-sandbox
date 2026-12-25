"""Hand-built polygons with two opposite turns, independent of the router."""
from copy import deepcopy
from math import cos, sin, tau
import unittest

from observer import validate


def snapshot(flips=(), seam=False):
    xy = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (5, -1), (4, -1),
          (4, 0), (4, 1), (3, 1), (2, 1), (1, 1), (0, 1), (0, 0), (0, -1),
          (-1, -1), (-1, 0)]
    bodies = [[x, y, 1.5] for x, y in xy]
    hits = []
    for key, (a, b, turn) in enumerate([(0, 14, -1), (4, 8, 1)]):
        z = 2 if key in flips else 1
        bodies[a][2], bodies[b][2] = z, 3 - z
        hits.append(dict(id=key, a=a, b=b, turn=turn, gap=2*z-3))
    if seam:
        bodies[0][0] = 0.125
        hits[0].update(a=14, b=17+8/9, turn=1, gap=-hits[0]["gap"]*17/18)
    return dict(bodies=bodies, crossings=hits, swaps=len(flips), clear_ticks=0)


def experiment():
    action = dict(op="swap", id=0)
    step = dict(action=deepcopy(action), ok=True, reason="confirmed", ticks=48,
                state=snapshot([0], seam=True))
    return dict(config=dict(actions=[action]), pd=[[0, 0, 1, 3], [1, 2, 2, 3]],
                anchors=[[0, 14], [4, 8]], initial=snapshot(), steps=[step],
                metrics=dict(steps=1, swaps=1, ticks=48, completed=False))


class ObserverTests(unittest.TestCase):
    def test_seam_and_unsorted_records(self):
        trace = experiment()
        trace["initial"]["crossings"].reverse()
        validate(trace)
        trace["initial"] = snapshot(seam=True)
        trace["steps"][0]["state"] = snapshot([0])
        validate(trace)

    def test_invalid_geometry_pd_or_counts(self):
        for path, value in [
            (("pd", 1, 2), 9), (("pd", 0), [0, 3, 1, 0]), (("anchors", 0), [14, 0]),
            (("initial", "crossings", 1, "id"), 0), (("initial", "crossings", 0, "a"), 1),
            (("initial", "crossings", 0, "turn"), 1), (("initial", "crossings", 0, "gap"), 1),
            (("initial", "bodies", 0, 2), float("nan")), (("initial", "bodies", 17, 0), -3),
            (("steps", 0, "state", "crossings"), []), (("steps", 0, "action", "id"), 1),
            (("steps", 0, "state", "swaps"), 0), (("steps", 0, "state", "clear_ticks"), 30),
            (("steps", 0, "ok"), 1), (("steps", 0, "ticks"), 0),
            (("metrics", "swaps"), True), (("metrics", "steps"), 0),
            (("metrics", "completed"), True), (("metrics", "ticks"), 24),
        ]:
            with self.subTest(path=path):
                trace = experiment()
                obj = trace
                for k in path[:-1]:
                    obj = obj[k]
                obj[path[-1]] = value
                with self.assertRaises(ValueError):
                    validate(trace)

    def test_no_flip_wrong_flip_or_double_flip(self):
        for flips in ([], [1], [0, 1]):
            trace = experiment()
            trace["steps"][0]["state"] = dict(snapshot(flips), swaps=1)
            with self.assertRaisesRegex(ValueError, "depth change"):
                validate(trace)

    def test_swap_cannot_relabel_or_translate_the_rope(self):
        trace = experiment()
        state = trace["steps"][0]["state"]
        state["crossings"][0]["id"], state["crossings"][1]["id"] = 1, 0
        with self.assertRaisesRegex(ValueError, "nonlocal"):
            validate(trace)
        trace = experiment()
        for point in trace["steps"][0]["state"]["bodies"]:
            point[0] += 3
        with self.assertRaisesRegex(ValueError, "nonlocal"):
            validate(trace)

    def test_rejection_wait_and_drag(self):
        trace = experiment()
        state = trace["steps"][0]["state"]
        for action, ok, ticks in [(dict(op="swap", id=99), False, 0),
                                  (dict(op="wait", ticks=5), True, 5),
                                  (dict(op="drag", body=2, delta=[0.2, 0], ticks=4), True, 40)]:
            trace["config"]["actions"].append(action)
            trace["steps"].append(dict(action=action, ok=ok, ticks=ticks,
                                       reason="test", state=deepcopy(state)))
        trace["metrics"].update(steps=4, ticks=93)
        validate(trace)
        trace["steps"][1]["state"]["bodies"][2][0] += 0.2
        with self.assertRaisesRegex(ValueError, "rolled back"):
            validate(trace)
        trace["steps"][1]["state"] = deepcopy(state)
        trace["steps"][3]["state"] = dict(snapshot([0, 1]), swaps=1)
        with self.assertRaisesRegex(ValueError, "unrequested"):
            validate(trace)

    def test_clear_dwell(self):
        trace = experiment()
        action = dict(op="drag", body=1, delta=[1, 0], ticks=30)
        trace["config"]["actions"].append(action)
        circle = [[2*cos(k*tau/18), 2*sin(k*tau/18), 1] for k in range(18)]
        state = dict(bodies=circle, crossings=[], clear_ticks=30, swaps=1)
        trace["steps"].append(dict(action=action, ok=True, reason="test", ticks=90, state=state))
        trace["metrics"].update(steps=2, completed=True, ticks=138)
        validate(trace)
        for ticks in (29, 91):
            state["clear_ticks"] = ticks
            with self.assertRaises(ValueError):
                validate(trace)
