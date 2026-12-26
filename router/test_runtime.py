"""Synthetic runtime manifests and traces, independent of the working tree."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import protocol
from router.test_protocol import sample


class RuntimeTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "router").mkdir()
        for name in protocol.RUNTIME_FILES:
            (self.root / name).write_bytes(b"synthetic\r\n")
        (self.root / "requirements.txt").write_bytes(b"fixture==1.0\r\n")
        self.enterContext(patch.object(protocol, "ROOT", self.root))
        self.enterContext(patch.object(protocol, "version", return_value="1.0"))
        self.pin = self.root / "runtime_compat.json"
        self.current = protocol.runtime()
        self.previous = dict(self.current, source_sha256=protocol.V100_SOURCE)

    def approve(self):
        data = {"v1.0.1": self.current["source_sha256"]}
        self.pin.write_text(json.dumps(data), encoding="utf-8")

    def test_manifest_order_line_endings_and_unrelated_files(self):
        # Derived independently from the v1.0.0 file names and synthetic bytes above.
        self.assertEqual(self.current["source_sha256"],
                         "9d1e4d6c66421f6e1330e9153a8e1372d025b1817250ba060cb47ffd40b7cc07")
        self.approve()
        (self.root / "board.gd").write_bytes(b"synthetic\n")
        for extra in ("notes.py", "router/extra.py", "unrelated.gd", "trial.json"):
            (self.root / extra).write_bytes(b"unrelated")
        self.assertEqual(protocol.runtime(), self.current)
        self.assertTrue(protocol.runtime_matches(self.previous, self.current))

    def test_only_one_explicit_forward_pair(self):
        self.assertTrue(protocol.runtime_matches(self.current, self.current))
        self.assertFalse(protocol.runtime_matches(self.previous, self.current))
        for bad in ("{}", "{", '{"v1.0.1":"*"}', '{"v1.0.1":null}',
                    '{"v1.0.1":"unapproved","v1.0.1":"' + self.current["source_sha256"] + '"}',
                    json.dumps({"v1.0.1": self.current["source_sha256"], "v1.0.2": "*"})):
            self.pin.write_text(bad, encoding="utf-8")
            with self.subTest(pin=bad):
                self.assertFalse(protocol.runtime_matches(self.previous, self.current))
        self.approve()
        self.assertTrue(protocol.runtime_matches(self.previous, self.current))
        self.assertFalse(protocol.runtime_matches(self.current, self.previous))
        for change in (dict(source_sha256="a"*64), dict(python="0"), dict(jolt="other"),
                       dict(packages={}), dict(packages={"fixture": "2.0"}), dict(extra=1)):
            with self.subTest(change=change):
                self.assertFalse(protocol.runtime_matches(dict(self.previous, **change), self.current))
                self.assertFalse(protocol.runtime_matches(self.previous, dict(self.current, **change)))

    def test_recheck_control_files_and_installed_versions(self):
        self.approve()
        with patch.object(protocol, "version", return_value="2.0"):
            self.assertFalse(protocol.runtime_matches(self.previous, self.current))
        for name in ("gameplay_motion.gd", "router/worker.py", "profiles.json", "protocol.py"):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(b"changed")
            with self.subTest(control=name):
                changed = protocol.runtime()
                self.assertNotEqual(self.current["source_sha256"], changed["source_sha256"])
                self.assertFalse(protocol.runtime_matches(self.previous, changed))
                self.assertFalse(protocol.runtime_matches(self.previous, self.current))
            path.write_bytes(original)

    def test_compatibility_never_bypasses_replay_checks(self):
        self.approve()
        old = dict(sample(), runtime=self.previous)
        new = dict(deepcopy(old), runtime=self.current)
        self.assertEqual(protocol.compare(old, new), 0)
        with self.assertRaisesRegex(ValueError, "runtime"):
            protocol.compare(new, old)
        for point in new["initial"]["bodies"]:
            point[2] += 0.03
        with self.assertRaisesRegex(ValueError, "drift"):
            protocol.compare(old, new)
