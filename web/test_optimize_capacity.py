import unittest

from .contract import MOBILE_BLOB_GZIP_LIMIT
from .optimize import repackage_search


class TestCapacityTargets(unittest.TestCase):
    def test_mobile_read_ceiling_is_below_the_asset_limit(self):
        from .contract import ASSET_LIMIT

        self.assertLess(MOBILE_BLOB_GZIP_LIMIT, ASSET_LIMIT)
        self.assertLessEqual(MOBILE_BLOB_GZIP_LIMIT, 320 * 1024)

    def test_repackaging_uses_the_shared_mobile_target(self):
        source = __import__("inspect").getsource(repackage_search)
        self.assertIn("MOBILE_BLOB_GZIP_LIMIT", source)
        self.assertNotIn("75_000", source)
        self.assertNotIn("165_000", source)


if __name__ == "__main__":
    unittest.main()
