"""Assemble the operational publication record for the GitHub Actions summary.

Reads the staged release report produced by ``web.ci.stage_dev.sh`` and the
deployment/verification outputs, then writes a JSON record that
``web.ops.summary`` renders in the workflow step summary.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from web.ops import unchanged


def env(name, default=""):
    return os.environ.get(name, default)


def read_evidence(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_bytes())
    except (ValueError, OSError):
        return None


def mismatch_failure(stage, after, verify_ok, expected_version):
    """Classify a post-deployment verification mismatch distinctly from other gaps."""
    if not (verify_ok and stage and after):
        return None
    fields = [field for field in ("snapshot_id", "manifest_sha256", "release_identity")
              if after.get(field) != stage.get(field)]
    if fields:
        return ("Post-deployment verification mismatch: hosted release tuple does not match "
                f"the staged release ({', '.join(fields)})")
    if expected_version and expected_version != after.get("web_deployment"):
        return ("Post-deployment verification mismatch: active Worker version "
                f"{after.get('web_deployment')} does not match expected {expected_version}")
    return None


def build_entry():
    base = Path(env("BASE_ROOT", "."))
    stage = read_evidence(base / "stage-report.json") or {}
    before = read_evidence(base / "active-before.json")
    after = read_evidence(base / "active-after.json")
    snapshot_id = stage.get("snapshot_id")
    deployment = env("WEB_DEPLOYMENT")
    verify_ok = env("VERIFY_OK") == "true"
    skipped = env("SKIP_UNCHANGED") == "true"
    start = env("DEPLOY_START")
    end = env("DEPLOY_END")
    if start and end:
        deployment_seconds = max(0, int(end) - int(start))
    else:
        deployment_seconds = None

    operation = env("OPERATION", env("DEV_OPERATION", "publish"))
    failed = env("FAILED_STEP") or None
    expected_failure = None
    result = "skipped_unchanged" if skipped else "deployed"
    expected_version = (before or {}).get("web_deployment") if skipped else deployment
    verified = (
        verify_ok and stage and before and after and unchanged(stage, after)
        and expected_version == after["web_deployment"]
    )
    rollback_destination = None
    original_release = before
    verification_source = {}
    if operation == "validate":
        verified = verify_ok and stage and before and before == after
        result = "validated"
    elif operation == "preflight":
        verified = bool(stage) and verify_ok
        result = "preflight"
        after = after or before
    elif operation == "observe":
        verified = bool(before) and before == after
        result = "observed"
    elif operation == "verify":
        verification_source = read_evidence(base / "verification-source.json") or {}
        original_release = verification_source.get("rollback_target")
        verified = verify_ok and stage and before and before == after and unchanged(stage, after)
        result = "verified_existing"
    elif operation in ("fail-before", "fail-stage"):
        expected_step = {"fail-before": "Gold snapshot download or validation failed",
                         "fail-stage": "Release staging failed"}[operation]
        verified = env("EXPECTED_FAILURE") == "true" and failed == expected_step and before and before == after
        if verified:
            expected_failure, failed = failed, None
        result = "controlled_failure"
    elif operation == "rollback-restore":
        trial = read_evidence(base / "rollback-trial.json") or {}
        rollback_destination = trial.get("rolled_back") or trial.get("rollback_target")
        original_release = trial.get("restored") or before
        verified = before and before == after == original_release and rollback_destination
        result = "rolled_back_restored"
    elif operation == "bootstrap":
        expected_version = deployment
        verified = verify_ok and stage and after and unchanged(stage, after) and expected_version == (after or {}).get("web_deployment")
        result = "deployed"
    if not failed and not verified:
        failed = "Publication evidence incomplete or active release did not match"
        if operation in ("publish", "bootstrap"):
            failed = mismatch_failure(stage, after, verify_ok, expected_version) or failed
    entry = {
        "environment": env("ENVIRONMENT", "dev"),
        "operation": operation,
        "requested_source": env("REQUESTED_SOURCE") or None,
        "requested_snapshot": env("SNAPSHOT_ID") or None,
        "snapshot_id": snapshot_id,
        "snapshot_published_at": stage.get("published_at_utc"),
        "web_deployment": deployment or None,
        "assets": stage.get("paths"),
        "gzip_bytes": stage.get("gzip_estimate"),
        "reused_assets": stage.get("reused_assets"),
        "generation_seconds": None,
        "deployment_seconds": deployment_seconds,
        "validation": "failed" if failed else {
            "controlled_failure": "Expected failure and unchanged active release verified",
            "validated": "Deterministic restaging, integration, and unchanged active release verified",
            "preflight": "Staging and capacity preflight passed; no deployment performed",
            "observed": "Active Worker, hosted manifest and global blob verified",
            "verified_existing": "Active release tuple, retained data and hosted browser checks verified",
            "rolled_back_restored": "Hosted rollback and restoration verified",
        }.get(result, "Staged release and hosted checks passed"),
        "failure": failed,
        "deployment_status": "succeeded" if deployment else (
            "failed" if env("DEPLOY_OUTCOME") == "failure" else "not_performed"
        ),
        "verification_status": "failed" if failed and (deployment or operation == "verify") else (
            "succeeded" if verified else "not_completed"
        ),
        "expected_failure": expected_failure,
        "result": "failed" if failed else result,
        "active_release": after,
        "desired_release_identity": stage.get("release_identity"),
    }

    entry["catalog"] = env("CATALOG", "dev_coc")
    entry["git_commit"] = env("GITHUB_SHA")
    entry["actions_run_id"] = env("GITHUB_RUN_ID")
    server = env("GITHUB_SERVER_URL", "https://github.com")
    repo = env("GITHUB_REPOSITORY")
    run_id = env("GITHUB_RUN_ID")
    entry["actions_run_url"] = (
        f"{server}/{repo}/actions/runs/{run_id}" if run_id else None
    )
    entry["capacity"] = stage.get("capacity")
    entry["raw_bytes"] = stage.get("raw")
    entry["retained_snapshots"] = stage.get("retained", [])
    entry["rollback_target"] = verification_source.get("rollback_target") if operation == "verify" else before
    entry["verifies_run_id"] = verification_source.get("run_id")
    entry["rollback_destination"] = rollback_destination
    entry["original_release"] = original_release
    entry["web_published_at"] = (
        datetime.fromtimestamp(int(end), timezone.utc).isoformat() if deployment and end else None
    )
    return entry


def main():
    base = Path(env("BASE_ROOT", "."))
    entry = build_entry()
    path = Path(env("RECORD_PATH", str(base / "publication-record.json")))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(entry))
    return bool(entry["failure"])


if __name__ == "__main__":
    raise SystemExit(main())
