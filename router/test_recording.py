"""Tiny native byte streams made in this test, never from player files."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import recording as rec


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


def manifest(folder, meta):
    meta["sha256"] = {k: sha256((folder / k).read_bytes()).hexdigest()
                      for k in ("frames.bin", "events.jsonl")}
    data = encode(meta)
    (folder / "meta.json").write_bytes(data)
    (folder / "meta.sha256").write_bytes((sha256(data).hexdigest() + "\n").encode())


def make(key, *, drift=0, crossing=False, source="player", reason="Waited."):
    folder = rec.ROOT / key
    folder.mkdir()
    # The second visit to the seam is over the first. Coordinates below
    # use world y, while the signed determinant uses screen-down y.
    if crossing:
        points = [(0, 0, 1), (1, 0, 1.5), (1, 1, 1.5), (0, 1, 1.5), (0, 0, 2),
                  (0, -1, 1.5), (-1, -1, 1.5), (-1, 0, 1.5)]
        hits = [(0, 0, 4, -1, 1, 0, 0)]
        pd = [[0, 1, 1, 0]]
    else:
        points = [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
        hits, pd = [], []
    data = bytearray()
    for frame in range(3):
        clear = 0 if hits else 30 + frame
        data += struct.pack("<IiIIII3dII", frame, -1, 4, clear, 0, len(hits), 12, 1, -2, 0, 1)
        for x, y, z in points:
            data += struct.pack("<3f", x, y, z + (drift if frame == 1 else 0))
        for h in hits:
            data += struct.pack("<7d", *h)
    (folder / "frames.bin").write_bytes(data)
    result = dict(op="wait", frame=2, ok=True, reason=reason)
    events = [dict(kind="request", frame=0, action=dict(op="wait", ticks=2)),
              dict(kind="result", **result)]
    (folder / "events.jsonl").write_bytes(b"".join(encode(e)+b"\n" for e in events))
    meta = dict(schema="knot-tape/1", source=source, id=key, initial=True,
                created_utc="2026-12-25T15:23:45Z", hz=60, body_count=len(points),
                frame_count=3, event_count=2, pd=pd, row_ids=list(range(len(pd))),
                next_id=1, seed=None, moves=[], anchors=[[0, 4]] if hits else [],
                source_pd=pd, certificate=[], engine="4.3", physics="JoltPhysicsServer3D",
                runtime={}, config=None, actions=[result],
                metrics=dict(steps=1, swaps=0, ticks=2, completed=not hits, simulation_s=2/60))
    manifest(folder, meta)
    return folder, meta


class TestRecording(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(rec, "ROOT", Path(temp.name)))

    def test_export_data_and_repeatability(self):
        reason = " \t=1+2"
        make("one", crossing=True, reason=reason)
        self.assertEqual(rec.verify("one"), rec.catalog()[0])
        self.assertEqual(rec.read_events("one")[1]["reason"], reason)
        a, b = rec.export("one"), rec.export("one")
        self.assertNotEqual(a, b)
        expected = {"actions.json", "metadata.json", "metrics.json", "events.jsonl", "trajectory.jsonl",
                    "frames.csv", "crossings.csv", "bodies.csv", "events.csv"}
        self.assertEqual({p.name for p in a.iterdir()}, expected)
        for name in expected:
            self.assertEqual((a / name).read_bytes(), (b / name).read_bytes())
        frames = [json.loads(line) for line in (a / "trajectory.jsonl").read_text().splitlines()]
        self.assertEqual([f["frame"] for f in frames], [0, 1, 2])
        self.assertEqual(frames[0]["bodies"][2], [1, -1, 1.5])
        self.assertEqual(frames[0]["focus_y"], -2)
        self.assertEqual(frames[2]["crossings"][0]["gap"], -1)
        with (a / "events.csv").open(newline="", encoding="utf8") as f:
            row = list(csv.DictReader(f))[1]
        self.assertEqual(row["reason"], "'" + reason)
        self.assertEqual(json.loads(row["payload_json"])["reason"], reason)

    def test_compare_every_tick_and_action(self):
        make("a")
        make("tiny", drift=0.01)
        self.assertAlmostEqual(rec.compare("a", "tiny"), 0.01, places=6)
        make("different", drift=0.03)
        with self.assertRaisesRegex(ValueError, "Frame 1"):
            rec.compare("a", "different")
        make("changed_result", reason="other")
        with self.assertRaisesRegex(ValueError, "actions"):
            rec.compare("a", "changed_result")

    def test_engine_and_action_detail_must_match(self):
        make("baseline")
        folder, m = make("newbuild")
        manifest(folder, dict(m, engine="4.3.other"))
        with self.assertRaisesRegex(ValueError, "engine"):
            rec.compare("baseline", "newbuild")
        for key, changed in (("body", {"body": 4}), ("request", {"request": {"op": "swap"}}),
                             ("late", {"frame": 3})):
            folder, m = make(key)
            event = dict(m["actions"][0], kind="result")
            event.update(changed)
            (folder / "events.jsonl").write_bytes(encode(event)+b"\n")
            if key == "late":
                m["actions"][0]["frame"] = 3
            manifest(folder, dict(m, event_count=1))
            with self.subTest(key=key), self.assertRaises(ValueError):
                rec.verify(key)

    def test_changed_signed_identity_and_noninitial_frame(self):
        make("from_source", crossing=True)
        folder, m = make("continued", crossing=True)
        stream = folder / "frames.bin"
        data = bytearray(stream.read_bytes())
        stride = 56 + 8*12 + 56
        for frame in range(3):
            base = frame*stride + 56
            struct.pack_into("<f", data, base+8, 2)
            struct.pack_into("<f", data, base+4*12+8, 1)
            struct.pack_into("<d", data, base+8*12+24, 1)
        stream.write_bytes(data)
        manifest(folder, m)
        with self.assertRaises(ValueError):
            rec.verify("continued")
        manifest(folder, dict(m, initial=False))
        rec.verify("continued")
        with self.assertRaisesRegex(ValueError, "signed crossing"):
            rec.compare("from_source", "continued")

    def test_reimport_and_agent_provenance(self):
        make("imported")
        folder, m = make("walked")
        m.update(seed=42.0, source_pd=[[0, 1, 1, 0]], moves=["R1-"],
                 certificate=[dict(move="R1-", pd=[], survivors=[None])])
        manifest(folder, m)
        self.assertEqual(rec.compare("walked", "imported"), 0)
        m["source"] = "agent"
        manifest(folder, m)
        with self.assertRaises(ValueError):
            rec.compare("walked", "imported")

    def test_digest_damage_and_trailing_bytes(self):
        for index, name in enumerate(("meta.json", "meta.sha256", "frames.bin", "events.jsonl")):
            key = f"broken{index}"
            folder, m = make(key)
            path = folder / name
            path.write_bytes(path.read_bytes() + b" ")
            with self.subTest(name=name), self.assertRaises(ValueError):
                rec.export(key)
            if name == "frames.bin":
                manifest(folder, m)
                with self.assertRaises(ValueError):
                    rec.verify(key)
        self.assertFalse((rec.ROOT / "exports").exists())

    def test_corrupt_frames_with_recomputed_digests(self):
        for index, (offset, fmt, value) in enumerate((
                (0, "I", 1), (4, "i", -2), (20, "I", 999999), (24, "d", float("nan")),
                (48, "I", 2), (56, "f", float("inf")), (56+8*12, "d", 0.5),
                (56+8*12+24, "d", 1), (56+8*12+40, "d", 10))):
            key = f"bad{index}"
            folder, m = make(key, crossing=True)
            frame_file = folder / "frames.bin"
            data = bytearray(frame_file.read_bytes())
            struct.pack_into("<"+fmt, data, offset, value)
            frame_file.write_bytes(data)
            manifest(folder, m)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                rec.verify(key)

    def test_invalid_json_and_result_forgery(self):
        for index, data in enumerate((
                b'{"frame":0,"frame":1,"kind":"move"}\n',
                b'{"kind":"move","frame":9}\n', b'{"kind":"move","frame":NaN}\n',
                b'{"kind":"move","frame":0,"x":1e500}\n', b'{"kind":"move","frame":0}',
                b'{"kind":"result","frame":2,"op":"swap","ok":true,"reason":"Waited."}\n',
                b'__import__("os")\n', b'x' * (rec.MIB+1))):
            key = f"event{index}"
            folder, m = make(key)
            (folder / "events.jsonl").write_bytes(data)
            manifest(folder, dict(m, event_count=1))
            with self.subTest(index=index), self.assertRaises(ValueError):
                rec.verify(key)

    def test_invalid_paths_and_metadata(self):
        for key in ("", "..", "../test", "a:b", "a/b", r"..\x", "NUL", "exports", "x"*81):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rec.verify(key)
        folder, m = make("unsafe")
        for field, value in (("id", "../test"), ("row_ids", [9]), ("frame_count", True),
                             ("body_count", 1281), ("moves", ["swap"]), ("created_utc", "now")):
            manifest(folder, dict(m, **{field: value}))
            with self.subTest(field=field), self.assertRaises(ValueError):
                rec.verify("unsafe")
        self.assertEqual(rec.catalog(), [])
        manifest(folder, m)
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaises(ValueError):
            rec.verify("unsafe")
        with patch.object(rec, "disk_usage") as disk:
            disk.return_value.free = 1024*rec.MIB
            with self.assertRaises(ValueError):
                rec.export("unsafe")
        self.assertFalse((rec.ROOT / "exports").exists())
