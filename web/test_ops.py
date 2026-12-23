import json
import tempfile
import unittest
from pathlib import Path

from .ops import check_environment, record, summary, trend


class OpsTest(unittest.TestCase):
    def test_environment_combinations(self):
        self.assertEqual(check_environment("dev", "dev_coc", "dev")["catalog"], "dev_coc")
        self.assertEqual(check_environment("pro", "pro_coc", "app")["catalog"], "pro_coc")
        for environment, catalog, worker in [
            ("dev", "pro_coc", "dev"),
            ("dev", "dev_coc", "app"),
            ("pro", "dev_coc", "app"),
            ("pro", "pro_coc", "dev"),
        ]:
            with self.assertRaises(ValueError):
                check_environment(environment, catalog, worker)

    def test_record_summary_and_trend(self):
        entry = record("dev", "20261206T175618Z-49a848df", "2026-12-06T17:56:18+00:00",
                       "06645edf-48ec-45cd-90f2-01afb8f846a4", 10_056, 199_276_919, 1_000,
                       12.5, 30.0, "passed")
        self.assertIn("Succeeded", summary(entry))
        with tempfile.TemporaryDirectory() as directory:
            for index, count in enumerate((9_821, 10_056)):
                saved = dict(entry, assets=count)
                Path(directory, f"{index}.json").write_text(json.dumps(saved))
            self.assertEqual(trend(directory), {
                "publications": 2, "first_assets": 9_821, "latest_assets": 10_056,
                "delta_assets": 235, "latest_percent": 50.28, "max_percent": 50.28,
            })

    def test_invalid_values(self):
        with self.assertRaises(ValueError):
            record("dev", "bad", "", "v", 1, 1, 0, 0, 0, "passed")
        with self.assertRaises(ValueError):
            record("dev", "20261206T175618Z-49a848df", "", "v", 0, 1, 0, 0, 0, "passed")


if __name__ == "__main__":
    unittest.main()
