import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from web.ci.resolve_snapshot import predecessor

CURRENT = "20261216T215650Z-83124ce0"
RECENT = "20261210T000000Z-00000001"
RETAINED = "20261206T175618Z-49a848df"
INVALID = "20261212T000000Z-00000002"


class PredecessorTest(unittest.TestCase):
    def test_prefers_active_predecessor_and_refuses_implicit_rollback(self):
        client = Mock()
        self.assertEqual(predecessor(client, "dev_coc", CURRENT, RETAINED), RETAINED)
        client.files.list_directory_contents.assert_not_called()
        with self.assertRaisesRegex(ValueError, "approved rollback"):
            predecessor(client, "dev_coc", RETAINED, CURRENT)

    def test_repeat_prefers_valid_hosted_predecessor(self):
        client = Mock()
        client.files.list_directory_contents.return_value = [
            SimpleNamespace(name=name, is_directory=True)
            for name in (RETAINED, RECENT, INVALID, CURRENT, "pending")
        ]

        def verify(_path, identifier, **_kwargs):
            if identifier == INVALID:
                raise ValueError("invalid DEV Gold manifest")

        with patch("web.ci.resolve_snapshot.download"), \
             patch("web.ci.resolve_snapshot.read_valid_manifest", side_effect=verify), \
             patch("web.ci.resolve_snapshot.hosted_manifest",
                   side_effect=lambda identifier, **_: (None, {} if identifier == RETAINED else None)):
            self.assertEqual(predecessor(client, "dev_coc", CURRENT, CURRENT), RETAINED)
