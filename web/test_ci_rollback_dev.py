import unittest
from unittest.mock import patch

from web.ci.rollback_dev import trial

ORIGINAL = {"web_deployment": "original"}
TARGET = {"web_deployment": "target"}


class RollbackTrialTest(unittest.TestCase):
    def test_restores_even_if_rollback_verification_fails(self):
        evidence = {}
        with patch("web.ci.rollback_dev.observe", return_value=ORIGINAL), \
             patch("web.ci.rollback_dev.activate") as activate, \
             patch("web.ci.rollback_dev.active_version", return_value=TARGET["web_deployment"]), \
             patch("web.ci.rollback_dev.verify", side_effect=[RuntimeError("unverified"), ORIGINAL]):
            with self.assertRaisesRegex(RuntimeError, "unverified"):
                trial(ORIGINAL, TARGET, evidence)
        self.assertEqual([call.args for call in activate.call_args_list], [("target",), ("original",)])
        self.assertEqual(evidence, {"restored": ORIGINAL})

    def test_does_not_overwrite_unexpected_active_version(self):
        with patch("web.ci.rollback_dev.observe", return_value=ORIGINAL), \
             patch("web.ci.rollback_dev.activate") as activate, \
             patch("web.ci.rollback_dev.active_version", return_value="unexpected"), \
             patch("web.ci.rollback_dev.verify", return_value=TARGET):
            with self.assertRaisesRegex(RuntimeError, "operator review"):
                trial(ORIGINAL, TARGET, {})
        activate.assert_called_once_with("target")
