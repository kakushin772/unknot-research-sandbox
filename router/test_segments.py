"""Tiny, generated volume chains. No scan of the user's recording library."""
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import recording as rec
from router.test_recording import delta, encode, make, manifest


class TestSegments(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(rec, "ROOT", Path(folder.name)))

    def volume(self, key, *, previous="", end="save", events=(), config=None,
               held=(-1, -1, -1), drift=0, **changes):
        source = "agent" if config else "player"
        folder, m = make(key, crossing=True, mode="gameplay", source=source, drift=drift)
        stream = folder / "frames.bin"
        raw = bytearray(stream.read_bytes())
        for i, body in enumerate(held):
            struct.pack_into("<i", raw, i * (len(raw)//3) + 4, body)
        stream.write_bytes(raw)
        (folder / "events.jsonl").write_bytes(b"".join(encode(e)+b"\n" for e in events))
        actions = [{k: v for k, v in e.items() if k != "kind"} for e in events if e["kind"] == "result"]
        m.update(initial=not previous, previous=previous, end_reason=end, warmup=90,
                 actions=actions, event_count=len(events), config=config,
                 config_json=json.dumps(config) if config else "")
        m["metrics"]["steps"] = len(actions)
        m.update(changes)
        manifest(folder, m)
        return folder, m

    def agent(self, prefix, drift=0):
        request = dict(op="wait", ticks=4)
        config = rec.protocol.configuration(dict(protocol=rec.protocol.SCHEMA, pd="[[0,1,1,0]]",
                                                  actions=[request], physics_mode="gameplay", seed=22))
        a, b = prefix+"A", prefix+"B"
        self.volume(a, end="segment", config=config,
                    events=[dict(kind="request", frame=0, action=request)])
        self.volume(b, previous=a, end="experiment", config=config, drift=drift,
                    events=[dict(kind="result", frame=2, op="wait", reason="Waited.", ok=True,
                                 request=request)])
        return [a, b]

    def player(self, prefix, delay=0.01):
        # Press and hold across one cut, then release on the duplicate
        # sample. Damping crosses a second cut with a result in volume 3.
        a, b, c = (prefix+s for s in "ABC")
        self.volume(a, end="segment", held=(-1, -1, 3),
                    events=[dict(kind="input", frame=1, op="press", button=1, x=500, y=200)])
        self.volume(b, previous=a, end="segment", held=(3, -1, -1),
                    events=[dict(kind="input", frame=0, op="release"), delta(0, delay)])
        self.volume(c, previous=b, events=[delta(0, 0.02), dict(
            kind="result", frame=2, op="drag", ok=True, reason="Drag settled.", body=3, start_frame=0)])
        return [a, b, c]

    def test_agent_request_crosses_boundary(self):
        left, right = self.agent("one"), self.agent("two", drift=0.01)
        self.assertEqual(rec.replay_chain(left[-1]), left)
        self.assertAlmostEqual(rec.compare_chain(left, right), 0.01, places=6)
        with self.assertRaisesRegex(ValueError, "Frame 1"):
            rec.compare_chain(left, self.agent("three", drift=0.03))

    def test_player_drag_across_two_cuts(self):
        left, right = self.player("one"), self.player("two")
        self.assertEqual(rec.replay_chain(left[-1]), left)
        self.assertEqual(rec.compare_chain(left, right), 0.0)
        with self.assertRaisesRegex(ValueError, "release_delta"):
            rec.compare_chain(left, self.player("altered", delay=0.015))

    def test_single_and_reordered_volumes(self):
        self.volume("single")
        self.assertEqual(rec.replay_chain("single"), ["single"])
        left, right = self.player("one"), self.player("two")
        with self.assertRaisesRegex(ValueError, "Different number"):
            rec.compare_chain(left, right[:-1])
        with self.assertRaisesRegex(ValueError, "reordered"):
            rec.compare_chain(left, [right[1], right[0], right[2]])
        with self.assertRaisesRegex(ValueError, "independent"):
            rec.compare_chain(left, left)
        with self.assertRaisesRegex(ValueError, "final volume"):
            rec.replay_chain(left[1])

    def test_manual_or_broken_chain(self):
        self.volume("stop")
        self.volume("manual", previous="stop")
        self.volume("cycle", previous="cycle")
        self.volume("missing", previous="unknown")
        self.volume("escape", previous="../other")
        self.volume("no_head", initial=False)
        self.volume("bad_tail", end="crash")
        self.volume("extra", initial=True, previous="stop")
        for key in ("manual", "cycle", "missing", "escape", "no_head", "bad_tail", "extra"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "--watch"):
                rec.replay_chain(key)

    def test_volume_metadata_and_hashes(self):
        folder, _ = self.volume("start", end="segment")
        for field, value in (("warmup", 89), ("runtime", {"source_sha256": "other"}),
                             ("engine", "other"), ("next_id", 2)):
            self.volume(field, previous="start", **{field: value})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                rec.replay_chain(field)
        self.volume("tail", previous="start")
        (folder / "events.jsonl").write_bytes(b" ")
        with self.assertRaisesRegex(ValueError, "--watch"):
            rec.replay_chain("tail")

    def test_boundary_must_match_even_within_replay_tolerance(self):
        self.volume("start", end="segment")
        self.volume("end", previous="start")
        self.volume("again", end="segment")
        self.volume("broken", previous="again", held=(2, -1, -1))
        with self.assertRaisesRegex(ValueError, "boundary"):
            rec.replay_chain("broken")
        with self.assertRaisesRegex(ValueError, "boundary"):
            rec.compare_chain(["start", "end"], ["again", "broken"])

    def test_unfinished_or_spurious_actions(self):
        press = dict(kind="input", frame=1, op="press", button=2, x=500, y=200)
        done = dict(kind="result", frame=2, op="swap", ok=False, reason="Lost.", start_frame=0, id=0)
        self.volume("start", end="segment", events=[press])
        self.volume("ok", previous="start", events=[done])
        self.assertEqual(rec.replay_chain("ok"), ["start", "ok"])
        for key, events in (("pending", []), ("wrong", [dict(done, op="drag")]),
                            ("start_time", [dict(done, start_frame=1)]), ("extra", [done, done]),
                            ("clock", [delta(1, 0.01), done])):
            self.volume(key, previous="start", events=events)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "--watch"):
                rec.replay_chain(key)

    def test_player_quit_keeps_only_the_observed_prefix(self):
        for button in (1, 2):
            before, after = f"original{button}", f"rerun{button}"
            event = dict(kind="input", frame=1, op="press", button=button, x=500, y=200)
            self.volume(before, end="quit", events=[event])
            self.volume(after, end="resimulation", events=[event])
            self.assertEqual(rec.replay_chain(before), [before])
            self.assertEqual(rec.compare_chain([before], [after]), 0.0)
        with self.assertRaisesRegex(ValueError, "Different unfinished"):
            rec.compare_chain(["original1"], ["rerun2"])

    def test_incomplete_agent(self):
        a, b = self.agent("case")
        config = rec.metadata(b)["config"]
        self.volume("truncated", previous=a, end="experiment", config=config)
        with self.assertRaisesRegex(ValueError, "Interrupted"):
            rec.replay_chain("truncated")


if __name__ == "__main__":
    unittest.main()
