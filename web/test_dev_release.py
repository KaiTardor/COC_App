import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .contract import encode
from .ci.live_dev import LiveAssets
from .dev_release import capacity, load, packed_bytes, release_identity, stage_release, validate
from .ops import unchanged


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

    def test_reuses_blob_compression_estimates_without_changing_stage_validation(self):
        blob = self.root / "blobs" / f"{self.leaf}.json"
        data = blob.read_bytes()
        estimates = {self.leaf: [len(data), packed_bytes(data)]}
        baseline = validate(self.root, {SNAPSHOT})
        with patch("web.dev_release.packed_bytes", wraps=packed_bytes) as measure:
            self.assertEqual(validate(self.root, {SNAPSHOT}, blob_sizes=estimates), baseline)
            self.assertFalse(any(args[0] == data for args, _ in measure.call_args_list))
        blob.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Content-address mismatch"):
            validate(self.root, {SNAPSHOT}, blob_sizes=estimates)

    def test_corrupt_blob_and_private_artifact(self):
        path = self.root / "blobs" / f"{self.leaf}.json"
        path.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Content-address mismatch"):
            validate(self.root, {SNAPSHOT})
        self.blob({"attacks": 0})
        (self.root / ".env").write_text("dummy", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "outside allowlist"):
            validate(self.root, {SNAPSHOT})

    def test_only_the_exact_public_request_url_of_each_environment_is_allowed(self):
        js = self.root / "assets" / "index-demo123.js"
        html = self.root / "index.html"
        for environment, origin, other in (
            ("dev", "https://coc-activation-dev.clanreport.workers.dev",
             "https://coc-activation-pro.clanreport.workers.dev"),
            ("pro", "https://coc-activation-pro.clanreport.workers.dev",
             "https://coc-activation-dev.clanreport.workers.dev"),
        ):
            html.write_text(
                f'<html data-environment="{environment}"><script src="/assets/index-demo123.js"></script>',
                encoding="utf-8",
            )
            public = f'const endpoint = "{origin}/request";'
            js.write_text(public, encoding="utf-8")
            validate(self.root, {SNAPSHOT}, environment=environment)
            for private in (
                f'"{origin}/activate"',
                f'"{origin}/admin/requests"',
                f'"{origin}/request?token=fixture"',
                f'"{origin}/request#token"',
                f'"{other}/request"',
                '"https://cloud.databricks.com"',
                'const DATABRICKS_TOKEN = "fixture";',
                '//# sourceMappingURL=index-demo123.js.map',
            ):
                with self.subTest(environment=environment, private=private):
                    js.write_text(f"{public}\n{private}", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Possible private configuration"):
                        validate(self.root, {SNAPSHOT}, environment=environment)

    def test_public_request_exception_is_limited_to_javascript_bundles(self):
        css = self.root / "assets" / "index-demo123.css"
        css.write_text(
            'body { background: url("https://coc-activation-pro.clanreport.workers.dev/request"); }',
            encoding="utf-8",
        )
        (self.root / "index.html").write_text(
            '<html data-environment="pro"><script src="/assets/index-demo123.js"></script>',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "Possible private configuration"):
            validate(self.root, {SNAPSHOT}, environment="pro")

    def test_capacity(self):
        self.assertEqual("ok", capacity(79, 100, 80, 90)["status"])
        self.assertEqual("warning", capacity(80, 100, 80, 90)["status"])
        self.assertEqual("critical", capacity(90, 100, 80, 90)["status"])
        with self.assertRaisesRegex(ValueError, "exceed"):
            capacity(101, 100, 80, 90)

    def test_release_identity_changes_with_config_and_every_asset(self):
        baseline = validate(self.root, {SNAPSHOT})
        active = {**baseline, "web_deployment": "active"}
        self.assertTrue(unchanged(baseline, active))
        (self.root / "_headers").write_text("different headers")
        self.assertFalse(unchanged(validate(self.root, {SNAPSHOT}), active))
        self.assertFalse(unchanged(baseline, {**active, "manifest_sha256": "0" * 64}))
        config = self.root / "example-config.json"
        config.write_bytes(b"{}")
        first = release_identity({"current.json": self.leaf}, config)
        config.write_bytes(b'{"compatibility_date":"2026-12-14"}')
        self.assertNotEqual(first, release_identity({"current.json": self.leaf}, config))

    def test_peer_release_is_identical_in_independent_processes(self):
        code = """
import sys
from pathlib import Path
import duckdb
from web.dev_release import canonical, load, stage_release
from web.optimize import Blobs
from web.public_views import PEERS
root, run, threads = sys.argv[1:]
root = Path(root)
with duckdb.connect() as con:
    con.execute(f"SET threads = {int(threads)}")
    con.execute('''
        create table dim_player as select i id_player, '#' || i player_tag from range(80) r(i);
        create table dim_cwl_group as select i id_group, i id_division from range(2) r(i);
        create table fct_war_attacks as
        select p.id_player id_attacker, date '2026-01-01' month_start_date, 'cwl' war_type,
            15 + i % 4 attacker_th, 15 + i // 4 defender_th, i % 2 id_group,
            1 + (p.id_player + i + j) % 3 stars
        from dim_player p, range(16) levels(i), range(6) attempts(j)
        where j < 1 + (p.id_player + i) % 6
    ''')
    rows = con.execute(PEERS).fetchall()
    assert len(rows) == 80 and all(row[-1] is not None for row in rows)
candidate = root / ('candidate-' + run)
candidate.mkdir()
blobs = Blobs(candidate)
manifest = load(next((root / 'versions').glob('*.json')))
manifest['public_views'] = {'peers': [blobs.adaptive('peers', {row[0]: [row[1:]]
                                                             for row in rows}, 512), 2]}
for path in (root / 'blobs').glob('*.json'):
    data = path.read_bytes()
    (candidate / 'blobs' / path.name).write_bytes(data)
    blobs.files[path.stem] = [len(data), 0]
(candidate / 'version.json').write_bytes(canonical(manifest))
(candidate / 'report.json').write_bytes(canonical(
    {'catalog': 'dev_coc', 'snapshot_id': manifest['snapshot_id'], 'files': blobs.files, 'routes': blobs.routes}
))
output = root / ('stage-' + run)
report = stage_release(candidate, None, root / 'dist', output, None, None, None,
                       {'limit': 20000, 'warn': 80, 'critical': 90})
print(report['release_identity'])
"""
        dist = self.root / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "assets" / "index-demo123.js").write_text("fixture")
        (dist / "index.html").write_text('<html lang="en"><head><script src="/assets/index-demo123.js"></script>')
        identities = [
            subprocess.check_output([sys.executable, "-c", code, str(self.root), run, threads],
                                    env={**os.environ, "PYTHONHASHSEED": seed}, text=True).strip()
            for run, threads, seed in (("a", "2", "11"), ("b", "4", "23"))
        ]
        self.assertEqual(*identities)
        first, second = (self.root / f"stage-{run}" for run in ("a", "b"))
        self.assertEqual({p.relative_to(first) for p in first.rglob("*")},
                         {p.relative_to(second) for p in second.rglob("*")})
        for path in first.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (second / path.relative_to(first)).read_bytes(), path.name)

        hosted = validate(first, {SNAPSHOT})
        stage = self.root / "with-retained"
        pretend_hosted = lambda name, **_: (first / name).read_bytes()
        with patch("web.ci.live_dev.fetch", side_effect=pretend_hosted):
            report = stage_release(self.root / "candidate-a", None, dist, stage, None, None, None,
                                   {"limit": 20000, "warn": 80, "critical": 90}, live=LiveAssets(hosted))
        self.assertTrue(unchanged(report, hosted))

        # A browser holding an old manifest must still get the exact old directory and leaf bytes.
        source = self.root / "candidate-a"
        manifest = load(source / "version.json")
        peer_root = manifest.pop("public_views")["peers"][0]
        old_blobs = {peer_root, *load(source / "blobs" / f"{peer_root}.json").values()}
        package = load(source / "report.json")
        package["files"] = {key: value for key, value in package["files"].items() if key not in old_blobs}
        package["routes"] = {}
        (source / "version.json").write_bytes(encode(manifest))
        (source / "report.json").write_bytes(encode(package))
        compatible = self.root / "compatible"
        with patch("web.ci.live_dev.fetch", side_effect=pretend_hosted):
            stage_release(source, None, dist, compatible, None, None, None,
                          {"limit": 20000, "warn": 80, "critical": 90}, live=LiveAssets(hosted))
        index = load(compatible / "versions" / f"{SNAPSHOT}.json")["compatibility_index"]
        self.assertEqual(set(load(compatible / "blobs" / f"{index}.json")), old_blobs)
        for address in old_blobs:
            path = Path("blobs") / f"{address}.json"
            self.assertEqual((compatible / path).read_bytes(), (first / path).read_bytes())
        repeated = stage_release(source, None, dist, self.root / "repeated", None, None, compatible,
                                 {"limit": 20000, "warn": 80, "critical": 90})
        self.assertTrue(unchanged(repeated, validate(compatible, {SNAPSHOT})))
