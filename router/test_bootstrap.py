"""Exercise the Jolt install gate with synthetic archives only."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import start


class TestJoltArchive(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name) / "fixture.zip"
        self.payload = {name: name.encode() for name in start.JOLT_FILES}

    def make_zip(self, prefix="", omit="", extra=""):
        with ZipFile(self.archive, "w") as z:
            for name, data in self.payload.items():
                if name != omit:
                    z.writestr(prefix + "addons/godot-jolt/" + name, data)
            z.writestr("other/unneeded.txt", b"irrelevant")
            if extra:
                z.writestr("wrapper/addons/godot-jolt/" + extra, b"ambiguous")
        return sha256(self.archive.read_bytes()).hexdigest()

    def test_release_and_wrapped_layouts(self):
        for prefix, variable in (("", "ZIP_HASH"), ("original/", "LEGACY_ZIP_HASH")):
            with self.subTest(prefix=prefix), patch.object(start, variable, self.make_zip(prefix)):
                self.assertEqual(start.jolt_payload(self.archive), self.payload)

    def test_missing_or_untrusted_archive(self):
        with self.assertRaisesRegex(SystemExit, "Missing"):
            start.jolt_payload(self.archive)
        self.make_zip()
        with self.assertRaisesRegex(SystemExit, "Unexpected Jolt SHA-256"):
            start.jolt_payload(self.archive)

    def test_missing_or_ambiguous_member(self):
        for option in ("omit", "extra"):
            digest = self.make_zip(**{option: start.JOLT_FILES[0]})
            with self.subTest(option=option), patch.object(start, "ZIP_HASH", digest):
                with self.assertRaisesRegex(SystemExit, "Expected exactly one"):
                    start.jolt_payload(self.archive)
