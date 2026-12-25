"""Hand-built polygons with two opposite turns, independent of the router."""
from copy import deepcopy
from math import cos, sin, tau
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from observer import validate
import profiles
from profiles import profile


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

    def test_custom_link_and_gap_on_action_boundaries(self):
        trace = experiment()
        trace["initial"]["bodies"][2][2] = 2.5
        validate(trace)
        changes = {"guard_max_link": 1.3}
        trace["config"].update(physics_mode="research", physics_overrides=changes)
        trace["physics_profile"] = profile("research", changes)
        with self.assertRaisesRegex(ValueError, "link"):
            validate(trace)

        trace = experiment()
        action = dict(op="wait", ticks=48)
        end = snapshot()
        end["bodies"][14][2] = 1.4
        end["crossings"][0]["gap"] = -0.4
        trace["config"]["actions"] = [action]
        trace["steps"][0].update(action=action, state=end)
        trace["metrics"]["swaps"] = 0
        validate(trace)
        changes = {"guard_gap": 0.5, "guard_rollback": 1}
        trace["config"].update(physics_mode="gameplay", physics_overrides=changes)
        trace["physics_profile"] = profile("gameplay", changes)
        with self.assertRaisesRegex(ValueError, "geometry"):
            validate(trace)

    def test_gameplay_guard_switch_is_derived_and_verified(self):
        for enabled in (0, 1):
            value = profile("gameplay", {"guard_rollback": enabled})
            self.assertIs(value["parameters"]["guard_single_flip"], bool(enabled))
            self.assertEqual(profiles.overrides(value), {"guard_rollback": 1} if enabled else {})
            self.assertEqual(profiles.validation_level(value), "strict" if enabled else "observational")
            value["parameters"]["guard_single_flip"] = not enabled
            with self.assertRaises(ValueError):
                profiles.overrides(value)
        for mode, changes in (("research", {"guard_rollback": 0}), ("gameplay", {"guard_rollback": True}),
                              ("gameplay", {"guard_single_flip": 1}), ("gameplay", {"guard_rollback": 2})):
            with self.subTest(mode=mode, changes=changes), self.assertRaises(ValueError):
                profile(mode, changes)

    def test_observational_transitions_still_require_real_measurements(self):
        trace = experiment()
        trace["config"]["physics_mode"] = "gameplay"
        trace["physics_profile"] = profile("gameplay")
        step = trace["steps"][0]
        # Observed two simultaneous flips and a reassigned crossing ID.
        step["state"] = dict(snapshot([0, 1]), swaps=1)
        step["state"]["crossings"][1]["id"] = 9
        validate(trace)
        self.assert_strict_rejection(trace)
        step["state"]["crossings"][1]["gap"] = 0.5
        with self.assertRaisesRegex(ValueError, "geometry"):
            validate(trace)
        step["state"] = snapshot()
        step["ok"] = False
        trace["metrics"]["swaps"] = 0
        step["state"]["bodies"][2][2] += 0.2
        validate(trace)
        self.assert_strict_rejection(trace)
        step["state"]["bodies"][2][2] = 5.0
        step["state"]["bodies"][14][2] = 1.1
        step["state"]["crossings"][0]["gap"] = -0.1
        validate(trace)
        self.assert_strict_rejection(trace)
        step["state"]["swaps"] = 1
        with self.assertRaisesRegex(ValueError, "swap count"):
            validate(trace)
        step["state"]["swaps"] = 0
        step["state"]["bodies"][2][2] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite"):
            validate(trace)

    def assert_strict_rejection(self, trace):
        for mode, changes in (("research", {}), ("gameplay", {"guard_rollback": 1})):
            check = deepcopy(trace)
            check["config"].update(physics_mode=mode, physics_overrides=changes)
            check["physics_profile"] = profile(mode, changes)
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                validate(check)

    def test_profiled_completion(self):
        square = [[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]
        state = dict(bodies=square, clear_ticks=1, swaps=0, crossings=[])
        trace = dict(config=dict(actions=[]), pd=[], anchors=[], steps=[], initial=state,
                     metrics=dict(steps=0, swaps=0, ticks=0, completed=False))
        validate(trace)
        trace["config"]["physics_mode"] = "research"
        trace["physics_profile"] = profile("research")
        validate(trace)
        trace["config"]["physics_mode"] = "gameplay"
        trace["physics_profile"] = profile("gameplay")
        with self.assertRaisesRegex(ValueError, "metrics"):
            validate(trace)
        trace["metrics"]["completed"] = True
        validate(trace)
        square[0][2] = 1.25
        with self.assertRaisesRegex(ValueError, "floor"):
            validate(trace)
        trace["physics_profile"]["parameters"]["clear_tolerance"] = 2
        with self.assertRaisesRegex(ValueError, "profile"):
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
