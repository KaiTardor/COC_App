"""Assemble the operational publication record for the GitHub Actions summary.

Reads the staged release report produced by ``web.ci.stage_dev.sh`` and the
deployment/verification outputs, then writes a JSON record that
``web.ops.summary`` renders in the workflow step summary.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from web.ci.live_dev import unchanged


def env(name, default=""):
    return os.environ.get(name, default)


def read_evidence(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_bytes())
    except (ValueError, OSError):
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

    failed = env("FAILED_STEP") or None
    expected_version = (before or {}).get("web_deployment") if skipped else deployment
    if not failed and not (
        verify_ok and stage and before and after and unchanged(stage, after)
        and expected_version == after["web_deployment"]
    ):
        failed = "Publication evidence incomplete or active release did not match"
    entry = {
        "environment": "dev",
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
        "validation": "failed" if failed else "Staged release and hosted checks passed",
        "failure": failed,
        "result": "failed" if failed else "skipped_unchanged" if skipped else "deployed",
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
    entry["rollback_target"] = before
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
