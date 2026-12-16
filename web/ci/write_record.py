"""Assemble the operational publication record for the GitHub Actions summary.

Reads the staged release report produced by ``web.ci.stage_dev.sh`` and the
deployment/verification outputs, then writes a JSON record that
``web.ops.summary`` renders in the workflow step summary.
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web.ops import record


def env(name, default=""):
    return os.environ.get(name, default)


def _load_stage(base):
    path = base / "stage-report.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_bytes())
    except (ValueError, OSError):
        return None


def build_entry():
    base = Path(env("BASE_ROOT", "."))
    stage = _load_stage(base)

    snapshot_id = env("SNAPSHOT_ID") or (stage or {}).get("snapshot_id", "")
    deployment = env("WEB_DEPLOYMENT")
    verify_ok = env("VERIFY_OK") == "true"
    start = env("DEPLOY_START")
    end = env("DEPLOY_END")
    if start and end:
        deployment_seconds = max(0, int(end) - int(start))
    else:
        deployment_seconds = None

    failed = env("FAILED_STEP")
    if not failed and (not stage or not deployment or not verify_ok or not env("ROLLBACK_VERSION")):
        failed = "Publication evidence incomplete"

    if stage is not None:
        entry = record(
            environment="dev",
            snapshot_id=snapshot_id,
            published_at=stage.get("published_at_utc", ""),
            deployment=deployment,
            assets=stage.get("paths", 0),
            gzip_bytes=stage.get("gzip_estimate", 0),
            reused=stage.get("reused_assets"),
            generation_seconds=None,
            deployment_seconds=deployment_seconds,
            validation="Staged release and hosted checks passed" if verify_ok else "Hosted checks did not pass",
            failed=failed or None,
        )
    else:
        entry = {
            "environment": "dev",
            "snapshot_id": snapshot_id or None,
            "snapshot_published_at": None,
            "web_deployment": deployment or None,
            "web_published_at": None,
            "assets": None,
            "gzip_bytes": None,
            "reused_assets": None,
            "generation_seconds": 0.0,
            "deployment_seconds": deployment_seconds,
            "validation": "failed",
            "failure": failed,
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
    entry["capacity"] = (stage or {}).get("capacity")
    entry["raw_bytes"] = (stage or {}).get("raw")
    entry["retained_snapshots"] = (stage or {}).get("retained", [])
    entry["rollback_target"] = {
        "snapshot_id": env("ROLLBACK_SNAPSHOT") or None,
        "web_deployment": env("ROLLBACK_VERSION") or None,
    }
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


if __name__ == "__main__":
    main()
