import hashlib
import tempfile
import unittest
from pathlib import Path

from .contract import encode
from .dev_release import capacity, validate


SNAPSHOT = "20261206T175618Z-49a848df"


class DevReleaseTest(unittest.TestCase):
    def setUp(self):
        context = tempfile.TemporaryDirectory()
        self.addCleanup(context.cleanup)
        self.root = Path(context.name)
        for directory in ("blobs", "versions", "assets"):
            (self.root / directory).mkdir()
        for filename in ("_headers", "_redirects", "robots.txt", "assets/index-demo123.js"):
            (self.root / filename).write_text("fixture", encoding="utf-8")
        (self.root / "index.html").write_text(
            '<html data-environment="dev"><script src="/assets/index-demo123.js"></script>',
            encoding="utf-8",
        )
        self.leaf = self.blob({"attacks": 0})
        directory = self.blob([self.leaf])
        nested_directory = self.blob([directory])
        manifest = {
            "snapshot_id": SNAPSHOT, "format_version": 2, "published_at_utc": "2026-12-06T17:56:18Z",
            "global": self.leaf, "coverage": self.leaf, "case": self.leaf,
            "search": {"player": {"tag": directory, "lex": nested_directory, "short": nested_directory,
                                  "grams": nested_directory, "counts": directory}},
            "profiles": {"history/player": directory},
            "ranking": {"scopes": self.leaf, "selectors": directory,
                        **{kind: {"aliases": self.leaf, "cold": directory, "hot": directory}
                           for kind in ("clan", "player")}},
        }
        data = encode(manifest)
        (self.root / "versions" / f"{SNAPSHOT}.json").write_bytes(data)
        (self.root / "current.json").write_bytes(encode({
            "snapshot_id": SNAPSHOT, "format_version": 2, "sha256": hashlib.sha256(data).hexdigest(),
        }))

    def blob(self, value):
        data = encode(value)
        address = hashlib.sha256(data).hexdigest()
        (self.root / "blobs" / f"{address}.json").write_bytes(data)
        return address

    def test_valid_and_missing_blob(self):
        result = validate(self.root, {SNAPSHOT})
        self.assertEqual(SNAPSHOT, result["snapshot_id"])
        (self.root / "blobs" / f"{self.leaf}.json").unlink()
        with self.assertRaisesRegex(ValueError, "Missing referenced blob"):
            validate(self.root, {SNAPSHOT})

    def test_corrupt_blob_and_private_artifact(self):
        path = self.root / "blobs" / f"{self.leaf}.json"
        path.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Content-address mismatch"):
            validate(self.root, {SNAPSHOT})
        self.blob({"attacks": 0})
        (self.root / ".env").write_text("dummy", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "outside allowlist"):
            validate(self.root, {SNAPSHOT})

    def test_capacity(self):
        self.assertEqual("ok", capacity(79, 100, 80, 90)["status"])
        self.assertEqual("warning", capacity(80, 100, 80, 90)["status"])
        self.assertEqual("critical", capacity(90, 100, 80, 90)["status"])
        with self.assertRaisesRegex(ValueError, "exceed"):
            capacity(101, 100, 80, 90)
