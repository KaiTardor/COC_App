import json
import tempfile
import unittest
from pathlib import Path

import duckdb

from . import search
from .benchmark import fixture
from .contract import Reader, Writer, digest, verify
from .publish import public_audit
from .rank_layout import materialize


class ServingEdges(unittest.TestCase):
    def test_exact_tag_precedes_exact_name_and_hidden_clans_do_not_consume_limit(self):
        # The input is already sorted by the SQL used in search.dimensions.
        rows = [("1", "#AB", "ZZ ab", "zz ab", None, 2, 1)]
        rows.extend(("2", f"#A{i:02}", "AB", "ab", None, 1, 1) for i in range(16))
        rows.append(("3", "#HIDDEN", "AB", "ab", None, 1, 0))
        rows.sort(key=lambda row: (row[3], row[1]))
        with tempfile.TemporaryDirectory() as work, duckdb.connect() as con:
            writer = Writer(Path(work))
            search.build_case_map(con, writer)
            count = search.build(writer, "clan", rows)
            for strategy in ("scan", "grams"):
                reader = Reader(writer.root, writer.files)
                result = search.lookup(reader, "clan", "ab", count, strategy)
                self.assertEqual(["#AB", *(f"#A{i:02}" for i in range(14))],
                                 [row["tag"] for row in result])
                self.assertEqual([], search.lookup(reader, "clan", "#HIDDEN", count, strategy))

    def test_manifest_detects_corruption(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            writer = Writer(root)
            writer.write("data.json", ["18446744073709551615", None, 0, []])
            writer.write("inventory.json", writer.files)
            writer.write("manifest.json", {"inventory_sha256": digest(root / "inventory.json")})
            verify(root)
            self.assertEqual(["18446744073709551615", None, 0, []],
                             json.loads((root / "data.json").read_bytes()))
            (root / "data.json").write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError, "Invalid public artifact"):
                verify(root)

    def test_rank_with_null_measures_zero_and_ties_at_cutoff(self):
        self.assertEqual(11, fixture())

    def test_rank_variant_can_surface_a_candidate_outside_the_default_top_100(self):
        rows = [(f"#{i:03}", "leader", 5, 3.0, 100.0, 100.0, 5, 15, 500.0, 5)
                for i in range(101)]
        rows.append(("#200", "long sample", 7, 0.0, 0.0, 0.0, 0, 0, 0.0, 7))
        variants = materialize("player", "triples", rows)
        self.assertEqual([5, 6, 8], list(variants))
        self.assertEqual(100, len(variants[5]))
        self.assertEqual([1, 7, "#200"], variants[6][0][:3])
        self.assertEqual([], variants[8])

    def test_public_audit_rejects_administrative_configuration(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            Writer(root).write("leak.json", {"databricks_token": "fixture"})
            with self.assertRaisesRegex(ValueError, "Possible private configuration"):
                public_audit(root)


if __name__ == "__main__":
    unittest.main()
