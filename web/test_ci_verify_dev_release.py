import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.ci import verify_dev_release


class VerifyExistingReleaseTest(unittest.TestCase):
    def test_failed_publish_can_be_verified_from_its_record_without_deployment(self):
        run = "50391459931"
        previous = "20261216T215650Z-83124ce0"
        active = "20261218T194647Z-766e8eb2"
        contents = {active: b"current manifest", previous: b"rollback manifest"}
        digest = lambda key: hashlib.sha256(contents[key]).hexdigest()
        stage = {"snapshot_id": active, "manifest_sha256": digest(active),
                 "release_identity": "1" * 64, "retained": [previous, active]}
        worker = "c3836acb-a37a-4d3b-add8-315f4b711493"
        expected = {key: stage[key] for key in ("snapshot_id", "manifest_sha256", "release_identity")}
        expected["web_deployment"] = worker
        rollback = {"snapshot_id": previous, "manifest_sha256": digest(previous)}
        record = {"operation": "publish", "environment": "dev", "catalog": "dev_coc",
                  "actions_run_id": run, "requested_snapshot": active, "desired_release_identity": "1" * 64,
                  "web_deployment": worker, "result": "failed", "rollback_target": rollback}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "stage-report.json").write_text(json.dumps(stage))
            (root / "publication-record.json").write_text(json.dumps(record))
            with patch.object(verify_dev_release, "observe_release", return_value=expected) as observe, \
                    patch.object(verify_dev_release, "hosted_manifest",
                                 side_effect=lambda key: (contents[key], {"global": key})), \
                    patch.object(verify_dev_release, "fetch") as fetch:
                verify_dev_release.verify(root, run, root / "verified")
            self.assertEqual(observe.call_count, 2)
            observe.assert_called_with(expected)
            self.assertEqual(fetch.call_count, 2)
            source = verify_dev_release.load(root / "verified" / "verification-source.json")
            self.assertEqual(source, {"run_id": run, "rollback_target": rollback})
