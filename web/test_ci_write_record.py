"""Tests for the operational record builder and summary."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from web.ci import write_record
from web.ops import summary

STAGE = {
    "snapshot_id": "20261216T215650Z-83124ce0",
    "published_at_utc": "2026-12-16T21:56:50.465228+00:00",
    "paths": 11981,
    "gzip_estimate": 320183685,
    "raw": 1249513441,
    "release_identity": "1" * 64,
    "manifest_sha256": "2" * 64,
    "data_pair": {"seconds": 79.4},
    "retained": [
        "20261206T175618Z-49a848df",
        "20261216T215650Z-83124ce0",
    ],
    "capacity": {
        "limit": 20000,
        "remaining": 8019,
        "percent": 59.9,
        "status": "ok",
        "warn_percent": 80,
        "critical_percent": 90,
    },
}
BEFORE = {
    "snapshot_id": STAGE["snapshot_id"],
    "web_deployment": "06645edf-48ec-45cd-90f2-01afb8f846a4",
    "manifest_sha256": "3" * 64,
    "release_identity": None,
}
AFTER = {
    "snapshot_id": STAGE["snapshot_id"],
    "web_deployment": "19d031e9-e415-4d5e-b459-cf5a93a8745e",
    "manifest_sha256": STAGE["manifest_sha256"],
    "release_identity": STAGE["release_identity"],
}


def stage_env(base):
    return {
        # Publication fixtures must not inherit a workflow operation such as DEV_OPERATION=validate.
        "DEV_OPERATION": "publish",
        "BASE_ROOT": str(base),
        "SNAPSHOT_ID": STAGE["snapshot_id"],
        "WEB_DEPLOYMENT": "19d031e9-e415-4d5e-b459-cf5a93a8745e",
        "VERIFY_OK": "true",
        "GITHUB_SHA": "aff34ac826b0eef1661be974b9d3ede4d9b3ede4d9",
        "GITHUB_RUN_ID": "49923044138",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": "KaiTardor/COC_App",
        "DEPLOY_START": "1766000000",
        "DEPLOY_END": "1766000075",
    }


class WriteRecordTest(unittest.TestCase):
    def test_browser_failure_does_not_reclassify_a_successful_deployment(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "active-before.json").write_text(json.dumps(BEFORE))
            (base / "active-after.json").write_text(json.dumps(AFTER))
            env = stage_env(base)
            env.update(FAILED_STEP="Retained-tab verification failed after deployment", DEPLOY_OUTCOME="success")
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["deployment_status"], "succeeded")
        self.assertEqual(entry["verification_status"], "failed")
        self.assertEqual(entry["rollback_target"], BEFORE)
        self.assertIn("Deployed · verification failed", summary(entry))

    def test_verification_recovers_from_failed_publish_without_deploying(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            for name in ("active-before.json", "active-after.json"):
                (base / name).write_text(json.dumps(AFTER))
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "verification-source.json").write_text(json.dumps({
                "run_id": "50391459931", "rollback_target": BEFORE,
            }))
            env = stage_env(base)
            env.update(DEV_OPERATION="verify", WEB_DEPLOYMENT="", DEPLOY_START="", DEPLOY_END="")
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["result"], "verified_existing")
        self.assertEqual(entry["deployment_status"], "not_performed")
        self.assertEqual(entry["verification_status"], "succeeded")
        self.assertEqual(entry["rollback_target"], BEFORE)
        self.assertEqual(entry["verifies_run_id"], "50391459931")

    def test_build_entry_reads_stage_report(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "active-before.json").write_text(json.dumps(BEFORE))
            (base / "active-after.json").write_text(json.dumps(AFTER))
            with mock.patch.dict(os.environ, stage_env(base), clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["environment"], "dev")
        self.assertEqual(entry["snapshot_id"], STAGE["snapshot_id"])
        self.assertEqual(entry["web_deployment"],
                         "19d031e9-e415-4d5e-b459-cf5a93a8745e")
        self.assertEqual(entry["assets"], 11981)
        self.assertEqual(entry["gzip_bytes"], 320183685)
        self.assertEqual(entry["capacity"]["remaining"], 8019)
        self.assertEqual(entry["git_commit"], "aff34ac826b0eef1661be974b9d3ede4d9b3ede4d9")
        self.assertEqual(entry["actions_run_id"], "49923044138")
        self.assertEqual(entry["actions_run_url"],
                         "https://github.com/KaiTardor/COC_App/actions/runs/49923044138")
        self.assertEqual(entry["rollback_target"]["snapshot_id"],
                         STAGE["snapshot_id"])
        self.assertEqual(entry["rollback_target"]["web_deployment"],
                         "06645edf-48ec-45cd-90f2-01afb8f846a4")
        self.assertEqual(entry["deployment_seconds"], 75)
        self.assertEqual(entry["result"], "deployed")
        text = summary(entry)
        for expected in ("Git commit", "aff34ac", "Actions run", "#49923044138",
                         "Catalog", "dev_coc", "Rollback target",
                         "20261206T175618Z-49a848df", "Capacity",
                         "remaining 8019 of 20000", "Deployment duration",
                         "75.0 s", "Validation", "hosted checks passed",
                         "1,249,513,441 bytes"):
            self.assertIn(expected, text)

    def test_skip_records_active_version_without_deployment(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            for name in ("active-before.json", "active-after.json"):
                (base / name).write_text(json.dumps(AFTER))
            env = stage_env(base)
            env.update(SKIP_UNCHANGED="true", WEB_DEPLOYMENT="", DEPLOY_START="", DEPLOY_END="")
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["result"], "skipped_unchanged")
        self.assertEqual(entry["active_release"], AFTER)
        self.assertIsNone(entry["web_deployment"])
        self.assertIsNone(entry["web_published_at"])
        self.assertIsNone(entry["deployment_seconds"])

    def test_build_entry_without_stage_reports_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            env = stage_env(Path(directory))
            env["VERIFY_OK"] = "false"
            env["WEB_DEPLOYMENT"] = ""
            env["FAILED_STEP"] = "Gold snapshot download or validation failed"
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["validation"], "failed")
        self.assertEqual(entry["failure"], env["FAILED_STEP"])
        self.assertIn("Failed", summary(entry))

    def test_publication_fixture_ignores_inherited_validate_operation(self):
        # Regression for run 49945418675: the workflow exports DEV_OPERATION=validate
        # globally, which must not leak into publication-record tests.
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "active-before.json").write_text(json.dumps(BEFORE))
            (base / "active-after.json").write_text(json.dumps(AFTER))
            with mock.patch.dict(os.environ, {"DEV_OPERATION": "validate"}):
                self.assertEqual(os.environ["DEV_OPERATION"], "validate")
                with mock.patch.dict(os.environ, stage_env(base), clear=True):
                    self.assertEqual(os.environ["DEV_OPERATION"], "publish")
                    entry = write_record.build_entry()
        self.assertEqual(entry["operation"], "publish")
        self.assertEqual(entry["result"], "deployed")

    def test_validate_operation_records_validated_result(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            for name in ("active-before.json", "active-after.json"):
                (base / name).write_text(json.dumps(BEFORE))
            env = stage_env(base)
            env.update(DEV_OPERATION="validate", WEB_DEPLOYMENT="", DEPLOY_START="", DEPLOY_END="")
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["operation"], "validate")
        self.assertEqual(entry["result"], "validated")
        self.assertIsNone(entry["failure"])
        self.assertIn("Validated · no deployment performed", summary(entry))

    def test_controlled_failure_requires_the_same_observed_release(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            before = base / "active-before.json"
            after = base / "active-after.json"
            before.write_text(json.dumps(BEFORE))
            after.write_text(json.dumps(BEFORE))
            env = stage_env(base)
            env.update(DEV_OPERATION="fail-stage", EXPECTED_FAILURE="true", FAILED_STEP="Release staging failed")
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
                after.write_text(json.dumps(AFTER))
                changed = write_record.build_entry()
        self.assertEqual(entry["result"], "controlled_failure")
        self.assertEqual(entry["expected_failure"], "Release staging failed")
        self.assertEqual(changed["result"], "failed")

    def test_rollback_restore_distinguishes_destination_from_original(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            rolled_back = {"snapshot_id": STAGE["snapshot_id"], "web_deployment": BEFORE["web_deployment"],
                           "manifest_sha256": BEFORE["manifest_sha256"], "release_identity": BEFORE["release_identity"]}
            restored = AFTER
            (base / "active-before.json").write_text(json.dumps(AFTER))
            (base / "active-after.json").write_text(json.dumps(AFTER))
            (base / "rollback-trial.json").write_text(json.dumps({
                "before": AFTER, "rollback_target": rolled_back, "rolled_back": rolled_back, "restored": restored,
            }))
            env = stage_env(base)
            env.update(OPERATION="rollback-restore", ENVIRONMENT="pro", CATALOG="pro_coc",
                       WEB_DEPLOYMENT="", DEPLOY_START="", DEPLOY_END="")
            env.pop("DEV_OPERATION", None)
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["result"], "rolled_back_restored")
        self.assertEqual(entry["environment"], "pro")
        self.assertEqual(entry["catalog"], "pro_coc")
        self.assertEqual(entry["rollback_destination"]["web_deployment"], rolled_back["web_deployment"])
        self.assertEqual(entry["original_release"]["web_deployment"], restored["web_deployment"])
        self.assertNotEqual(entry["rollback_destination"]["web_deployment"], entry["original_release"]["web_deployment"])
        text = summary(entry)
        self.assertIn("Rollback destination", text)
        self.assertIn("Original / restored release", text)

    def test_bootstrap_records_deployed_release_when_observed_after(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "active-before.json").write_text(json.dumps({
                "snapshot_id": None, "web_deployment": None,
                "manifest_sha256": None, "release_identity": None,
            }))
            (base / "active-after.json").write_text(json.dumps(AFTER))
            env = stage_env(base)
            env.update(OPERATION="bootstrap", ENVIRONMENT="pro", CATALOG="pro_coc")
            env.pop("DEV_OPERATION", None)
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["operation"], "bootstrap")
        self.assertEqual(entry["result"], "deployed")
        self.assertIsNone(entry["failure"])
        self.assertEqual(entry["web_deployment"], AFTER["web_deployment"])
        self.assertEqual(entry["active_release"]["manifest_sha256"], AFTER["manifest_sha256"])
        self.assertEqual(entry["rollback_target"]["web_deployment"], None)

    def test_bootstrap_fails_when_post_deploy_observation_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "active-before.json").write_text(json.dumps({
                "snapshot_id": None, "web_deployment": None,
                "manifest_sha256": None, "release_identity": None,
            }))
            # active-after.json intentionally missing: observe step did not run.
            env = stage_env(base)
            env.update(OPERATION="bootstrap", ENVIRONMENT="pro", CATALOG="pro_coc")
            env.pop("DEV_OPERATION", None)
            with mock.patch.dict(os.environ, env, clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["operation"], "bootstrap")
        self.assertEqual(entry["result"], "failed")
        self.assertEqual(entry["failure"], "Publication evidence incomplete or active release did not match")

    def test_post_deploy_tuple_mismatch_is_classified_explicitly(self):
        # Run 50233594560: the deployment succeeded and hosted verification
        # passed, but the observation still saw the previous snapshot.
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "stage-report.json").write_text(json.dumps(STAGE))
            (base / "active-before.json").write_text(json.dumps(BEFORE))
            stale = {**AFTER, "snapshot_id": "20261217T191131Z-023278c1",
                     "manifest_sha256": "9" * 64}
            (base / "active-after.json").write_text(json.dumps(stale))
            with mock.patch.dict(os.environ, stage_env(base), clear=True):
                entry = write_record.build_entry()
        self.assertEqual(entry["result"], "failed")
        self.assertTrue(entry["failure"].startswith("Post-deployment verification mismatch"))
        self.assertIn("snapshot_id", entry["failure"])
        self.assertIn("manifest_sha256", entry["failure"])
        self.assertNotIn("Deployment failed", entry["failure"])
        self.assertIn("Post-deployment verification mismatch", summary(entry))



if __name__ == "__main__":
    unittest.main()
