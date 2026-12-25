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


def make(key, *, drift=0, crossing=False, source="player", reason="Waited.",
         mode="research", clear_start=30):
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
        clear = 0 if hits else max(0, clear_start + frame)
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
                runtime={}, config=None, actions=[result], physics_profile=rec.profiles.profile(mode),
                metrics=dict(steps=1, swaps=0, ticks=2, completed=not hits, simulation_s=2/60))
    manifest(folder, meta)
    return folder, meta


def install_events(folder, meta, *events):
    sequence = [*events, dict(kind="result", **meta["actions"][0])]
    (folder / "events.jsonl").write_bytes(b"".join(encode(e)+b"\n" for e in sequence))
    meta["event_count"] = len(sequence)
    manifest(folder, meta)


def delta(frame, duration):
    return dict(kind="release_delta", frame=frame, dt64=struct.pack("<d", duration).hex())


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

    def test_gameplay_completion_and_mode_isolation(self):
        folder, m = make("play", mode="gameplay", clear_start=-1)
        params = m["physics_profile"]["parameters"]
        stream = folder / "frames.bin"
        data = bytearray(stream.read_bytes())
        stride = 56 + m["body_count"]*12
        summary = rec.verify("play")
        self.assertEqual(summary["physics_mode"], "gameplay")
        self.assertEqual(summary["physics_fingerprint"], m["physics_profile"]["sha256"])
        self.assertFalse(summary["legacy"])
        self.assertTrue(summary["metrics"]["completed"])
        make("study")
        with self.assertRaisesRegex(ValueError, "physics_mode"):
            rec.compare("play", "study")
        make("early", clear_start=-1)
        with self.assertRaisesRegex(ValueError, "final metrics"):
            rec.verify("early")
        z = params["clear_center_z"] + params["clear_tolerance"] + 0.05
        struct.pack_into("<f", data, stride*2+56+8, z)
        stream.write_bytes(data)
        manifest(folder, m)
        with self.assertRaisesRegex(ValueError, "floor"):
            rec.verify("play")

    def test_r5_requires_known_source_and_retains_validation(self):
        folder, m = make("old")
        preset = m.pop("physics_profile")
        manifest(folder, m)
        with self.assertRaisesRegex(ValueError, "Missing physics"):
            rec.verify("old")
        m["runtime"] = {"source_sha256": rec.R5_SOURCE}
        manifest(folder, m)
        summary = rec.verify("old")
        self.assertTrue(summary["legacy"])
        self.assertEqual(summary["physics_mode"], "research")
        self.assertEqual(summary["physics_fingerprint"], rec.R5_SOURCE)
        exported = rec.export("old")
        meta = json.loads((exported / "metadata.json").read_bytes())
        self.assertTrue(meta["legacy"])
        self.assertNotIn("physics_profile", meta)
        with (exported / "frames.csv").open(newline="", encoding="utf8") as frames:
            row = next(csv.DictReader(frames))
        first = json.loads((exported / "trajectory.jsonl").read_bytes().splitlines()[0])
        for item in (meta, row, first):
            self.assertEqual(item["physics_mode"], "research")
            self.assertEqual(item["physics_fingerprint"], rec.R5_SOURCE)
        make("new")
        with self.assertRaisesRegex(ValueError, "R5"):
            rec.compare("old", "new")
        for change in (dict(physics_profile=preset), dict(config={"physics_mode": "research"}),
                       dict(metrics=dict(m["metrics"], completed=False))):
            manifest(folder, dict(m, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                rec.verify("old")

    def test_profile_tampering_with_valid_checksums(self):
        folder, m = make("edited")
        preset = m["physics_profile"]
        for change in (dict(physics_profile=dict(preset, sha256="0"*64)),
                       dict(physics_profile=dict(preset, mode="gameplay")),
                       dict(physics_mode="gameplay"), dict(legacy=True),
                       dict(physics_fingerprint="0"*64),
                       dict(source="agent", config={"physics_mode": "gameplay"})):
            manifest(folder, dict(m, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                rec.verify("edited")

    def test_custom_recording_provenance_and_exports(self):
        folder, m = make("custom")
        changes = {"gravity": 13.5}
        m["physics_profile"] = rec.profiles.profile("research", changes)
        manifest(folder, m)
        summary = rec.verify("custom")
        self.assertEqual(summary, rec.catalog()[0])
        self.assertIs(summary["physics_custom"], True)
        self.assertEqual(summary["physics_overrides"], changes)
        exported = rec.export("custom")
        meta = json.loads((exported / "metadata.json").read_bytes())
        self.assertEqual(meta["physics_overrides"], changes)
        first = json.loads((exported / "trajectory.jsonl").read_bytes().splitlines()[0])
        self.assertIs(first["physics_custom"], True)
        with (exported / "frames.csv").open(newline="", encoding="utf8") as frames:
            self.assertEqual(next(csv.DictReader(frames))["physics_custom"], "True")
        make("preset")
        with self.assertRaisesRegex(ValueError, "physics_fingerprint"):
            rec.compare("custom", "preset")
        m.update(source="agent", config=dict(physics_mode="research", physics_overrides=changes))
        manifest(folder, m)
        rec.verify("custom")
        for change in (dict(config={"physics_mode": "research"}),
                       dict(config=dict(physics_mode="research", physics_overrides={"gravity": 15})),
                       dict(physics_custom=False), dict(physics_overrides={})):
            manifest(folder, dict(m, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                rec.verify("custom")

    def test_custom_guard_limits_during_swap(self):
        folder, m = make("links", mode="gameplay", clear_start=-1)
        stream = folder / "frames.bin"
        data = bytearray(stream.read_bytes())
        offset = 56 + 4*12  # Modify the middle frame only.
        struct.pack_into("<f", data, offset+56+8, 2)
        stream.write_bytes(data)
        manifest(folder, m)
        rec.verify("links")
        m["physics_profile"] = rec.profiles.profile("gameplay", {"guard_max_link": 1.3, "guard_rollback": 1})
        manifest(folder, m)
        with self.assertRaisesRegex(ValueError, "link"):
            rec.verify("links")
        struct.pack_into("<I", data, offset+48, 1)
        stream.write_bytes(data)
        manifest(folder, m)
        rec.verify("links")
        folder, m = make("depth", mode="gameplay", crossing=True)
        stream = folder / "frames.bin"
        data = bytearray(stream.read_bytes())
        offset = 56 + 8*12 + 56
        struct.pack_into("<I", data, offset+48, 1)
        struct.pack_into("<f", data, offset+56+4*12+8, 1.4)
        struct.pack_into("<d", data, offset+56+8*12+24, -0.4)
        stream.write_bytes(data)
        manifest(folder, m)
        rec.verify("depth")
        m["physics_profile"] = rec.profiles.profile("gameplay", {"guard_gap": 0.5, "guard_rollback": 1})
        manifest(folder, m)
        with self.assertRaisesRegex(ValueError, "Crossing"):
            rec.verify("depth")

    def test_unguarded_geometry_and_export_labels(self):
        folder, m = make("observed", crossing=True, mode="gameplay")
        stream = folder / "frames.bin"
        data = bytearray(stream.read_bytes())
        stride = 56 + 8*12 + 56
        for frame in (1, 2):
            body = frame*stride + 56
            struct.pack_into("<f", data, body+12+8, 5.0)
            struct.pack_into("<f", data, body+4*12+8, 1.1)
            hit = body + 8*12
            struct.pack_into("<d", data, hit, frame+8)
            struct.pack_into("<d", data, hit+24, -0.1)
        stream.write_bytes(data)
        manifest(folder, m)
        self.assertEqual(rec.verify("observed")["validation"], "observational")
        output = rec.export("observed")
        with (output / "frames.csv").open(newline="", encoding="utf8") as frames:
            row = next(csv.DictReader(frames))
        first = json.loads((output / "trajectory.jsonl").read_bytes().splitlines()[0])
        for obj in (row, first, json.loads((output / "metadata.json").read_bytes())):
            self.assertEqual(obj["validation"], "observational")
        original = bytes(data)
        struct.pack_into("<d", data, 56+8*12, 9)
        stream.write_bytes(data)
        manifest(folder, m)
        with self.assertRaisesRegex(ValueError, "Initial IDs"):
            rec.verify("observed")
        data[:] = original
        stream.write_bytes(data)
        manifest(folder, m)
        manifest(folder, dict(m, validation="strict"))
        with self.assertRaisesRegex(ValueError, "validation"):
            rec.verify("observed")
        guarded = rec.profiles.profile("gameplay", {"guard_rollback": 1})
        manifest(folder, dict(m, physics_profile=guarded))
        with self.assertRaisesRegex(ValueError, "link"):
            rec.verify("observed")
        struct.pack_into("<d", data, hit+24, -0.4)
        stream.write_bytes(data)
        manifest(folder, m)
        with self.assertRaisesRegex(ValueError, "geometry"):
            rec.verify("observed")

    def test_known_r6_recordings_are_strict_and_read_only(self):
        # Preset fingerprints from dcbded3, independent of the compatibility reader.
        fingerprints = {"gameplay": "974c2ceddd4f1b052546eee0adb7207537ab286506729798b409149ff6afa398",
                        "research": "e75d7cef4aa2c41ec2c52c814359c21d85d8c9e6c6a01434face1704aed1b879"}
        for mode, fingerprint in fingerprints.items():
            key = "old_" + mode
            folder, m = make(key, mode=mode)
            m["runtime"]["source_sha256"] = rec.R6_SOURCE
            preset = m["physics_profile"]
            if mode == "gameplay":
                p = preset["parameters"]
                p.pop("release_clock")
                p.update(revision="r6-stable-adaptation-1", release_ticks=30,
                         guard_rollback=True, guard_single_flip=True)
                for field in ("stable_frame_limit", "stable_link_limit", "stable_stretch_speed",
                              "stable_stretch_passes"):
                    p.pop(field, None)
            preset["sha256"] = fingerprint
            manifest(folder, m)
            self.assertEqual(rec.verify(key)["legacy_version"], "R6")
            meta = json.loads((rec.export(key) / "metadata.json").read_bytes())
            self.assertTrue(meta["legacy"])
            self.assertEqual(meta["validation"], "strict")
            self.assertEqual(meta["physics_fingerprint"], fingerprint)
            with self.assertRaisesRegex(ValueError, "R6"):
                rec.compare(key, key)
            # A custom R6 agent preset must match both its digest and its request.
            preset["parameters"]["mass"] = 1.2
            preset["custom"] = True
            raw = json.dumps(dict(mode=mode, parameters=preset["parameters"]),
                             sort_keys=True, separators=(",", ":")).encode()
            preset["sha256"] = sha256(raw).hexdigest()
            m.update(source="agent", config=dict(physics_mode=mode, physics_overrides={"mass": 1.2}))
            manifest(folder, m)
            self.assertEqual(rec.verify(key)["physics_overrides"], {"mass": 1.2})
            m["config"]["physics_overrides"]["mass"] = 1.5
            manifest(folder, m)
            with self.assertRaises(ValueError):
                rec.verify(key)

    def test_r7_profiles_retain_timing_and_guard_identity(self):
        # Frozen fingerprints from the 9ab270f tree, before the render clock.
        cases = (
            ("gameplay", 0, "b303fe3cb72efa3bbd43148bf81826d68d00279dee8ec77b6c8f7f67c75967cb"),
            ("gameplay", 1, "0ff90ecb07d9c46a8be182242a200ca5d0589a070064d5c082698eff405ae25c"),
            ("research", 1, "e75d7cef4aa2c41ec2c52c814359c21d85d8c9e6c6a01434face1704aed1b879"))
        for mode, guard, fingerprint in cases:
            key = f"r7_{mode}_{guard}"
            folder, m = make(key, mode=mode)
            m["runtime"]["source_sha256"] = rec.R7_SOURCE
            preset = m["physics_profile"]
            changes = {}
            if mode == "gameplay":
                params = preset["parameters"]
                self.assertEqual(params.pop("release_clock"), "render_delta")
                self.assertNotIn("release_ticks", params)
                params.update(revision="r7-stable-1", release_ticks=30,
                              guard_rollback=guard, guard_single_flip=bool(guard))
                if guard:
                    changes["guard_rollback"] = 1
            preset.update(custom=bool(changes), sha256=fingerprint)
            m.update(source="agent", config=dict(physics_mode=mode, physics_overrides=changes))
            manifest(folder, m)
            summary = rec.verify(key)
            self.assertEqual(summary["legacy_version"], "R7")
            self.assertEqual(summary["validation"], "strict" if guard else "observational")
            meta = json.loads((rec.export(key) / "metadata.json").read_bytes())
            self.assertEqual(meta["physics_profile"], preset)
            self.assertEqual(meta["physics_overrides"], changes)
            make("current_" + key, mode=mode)
            with self.assertRaisesRegex(ValueError, "R7"):
                rec.compare(key, "current_" + key)
            install_events(folder, m, dict(kind="input", op="release", frame=0), delta(1, 0.01))
            with self.assertRaisesRegex(ValueError, "release_delta"):
                rec.verify(key)

    def test_exact_render_timing_and_order(self):
        release = dict(kind="input", op="release", frame=0)
        marker = dict(kind="input", op="labels", frame=1, show=True)
        pulse = delta(1, 1/60)
        original = (release, pulse, marker, delta(1, 1.0))
        install_events(*make("timed", mode="gameplay"), *original)
        install_events(*make("again", mode="gameplay"), *original)
        self.assertEqual(rec.compare("timed", "again"), 0)
        folder = rec.export("timed")
        exported = [json.loads(line) for line in (folder / "events.jsonl").read_bytes().splitlines()]
        self.assertEqual(exported[:-1], list(original))
        with (folder / "events.csv").open(newline="", encoding="utf8") as f:
            self.assertEqual(list(csv.DictReader(f))[1]["dt64"], pulse["dt64"])
        for index, altered in enumerate((
                (release, marker, pulse, original[-1]),
                (release, dict(pulse, frame=0), marker, original[-1]),
                (release, delta(1, 1/60+1e-16), marker, original[-1]),
                original[:-1])):
            key = f"changed{index}"
            install_events(*make(key, mode="gameplay"), *altered)
            rec.verify(key)
            with self.subTest(change=index), self.assertRaisesRegex(ValueError, "release_delta"):
                rec.compare("timed", key)

    def test_invalid_clock_events_and_continuations(self):
        folder, m = make("clock", mode="gameplay")
        release = dict(kind="input", op="release", frame=1)
        pulse = delta(1, 0.01)
        for raw in (None, 123, "ff", "A"*16, "g"*16, "0"*15+" ", "0"*18,
                    *(delta(1, d)["dt64"] for d in (0, -0.1, 1.01, float("nan"), float("inf")))):
            install_events(folder, m, release, dict(pulse, dt64=raw))
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                rec.verify("clock")
        install_events(folder, m, pulse, release)
        with self.assertRaisesRegex(ValueError, "release_delta"):
            rec.verify("clock")
        manifest(folder, dict(m, initial=False))
        rec.verify("clock")
        manifest(folder, dict(m, end_reason="segment"))
        rec.verify("clock")
        install_events(*make("research_clock"), release, pulse)
        with self.assertRaisesRegex(ValueError, "release_delta"):
            rec.verify("research_clock")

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
        m["config"] = {"physics_mode": "research"}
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
