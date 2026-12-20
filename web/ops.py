"""Environment guards, capacity trends and operational records for web publications."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ENVIRONMENTS = {
    "dev": {"catalog": "dev_coc", "worker": "clanreport-web-dev"},
    "pro": {"catalog": "pro_coc", "worker": "clanreport-web"},
}
SNAPSHOT = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]{8}")


def check_environment(environment, catalog, worker):
    """Reject mixed environment settings instead of choosing one implicitly."""
    expected = ENVIRONMENTS.get(environment)
    if expected is None:
        raise ValueError(f"Unknown environment: {environment}")
    if catalog != expected["catalog"] or worker != expected["worker"]:
        raise ValueError(
            f"{environment} requires {expected['catalog']} and {expected['worker']}; "
            f"got {catalog} and {worker}"
        )
    return expected


def unchanged(stage, observed):
    return bool(observed.get("release_identity") == stage["release_identity"]
                and observed["snapshot_id"] == stage["snapshot_id"]
                and observed["manifest_sha256"] == stage["manifest_sha256"])


def record(environment, snapshot_id, published_at, deployment, assets, gzip_bytes, reused,
           generation_seconds, deployment_seconds, validation, failed=None):
    if not SNAPSHOT.fullmatch(snapshot_id):
        raise ValueError("Invalid snapshot ID")
    if assets < 1 or gzip_bytes < 1:
        raise ValueError("Asset count and package size must be positive")
    return {
        "environment": environment,
        "snapshot_id": snapshot_id,
        "snapshot_published_at": published_at,
        "web_deployment": deployment,
        "web_published_at": datetime.now(timezone.utc).isoformat(),
        "assets": assets,
        "gzip_bytes": gzip_bytes,
        "reused_assets": reused,
        "generation_seconds": generation_seconds,
        "deployment_seconds": deployment_seconds,
        "validation": validation,
        "failure": failed,
    }


def _rollback_text(target):
    if not isinstance(target, dict) or not target:
        return None
    parts = []
    if target.get("snapshot_id"):
        parts.append(str(target["snapshot_id"]))
    if target.get("web_deployment"):
        parts.append(f"`{target['web_deployment']}`")
    if target.get("manifest_sha256"):
        parts.append(f"`{target['manifest_sha256']}`")
    return " / ".join(parts) if parts else None


def _capacity_text(capacity):
    if not isinstance(capacity, dict) or not capacity:
        return None
    parts = []
    remaining = capacity.get("remaining")
    limit = capacity.get("limit")
    if remaining is not None:
        parts.append(f"remaining {remaining} of {limit}")
    percent = capacity.get("percent")
    if percent is not None:
        parts.append(f"{percent}%")
    status = capacity.get("status")
    if status:
        parts.append(str(status))
    return " / ".join(parts) if parts else None


def summary(entry):
    """GitHub Actions summary; public-safe fields only."""
    state = ("Deployed · verification failed" if entry.get("deployment_status") == "succeeded"
             else "Failed") if entry.get("failure") else {
        "skipped_unchanged": "Skipped · desired release already active",
        "deployed": "Deployed",
        "validated": "Validated · no deployment performed",
        "preflight": "Preflight passed · no deployment performed",
        "observed": "Active release verified · no deployment performed",
        "verified_existing": "Existing release verified · no deployment performed",
        "controlled_failure": "Controlled failure verified · active release unchanged",
        "rolled_back_restored": "Rollback and restoration verified",
    }.get(entry.get("result"), "Succeeded")
    lines = [
        f"## Web publication · {entry.get('environment', 'unknown')}",
        "",
        f"**{state}**",
        "",
        "| Field | Value |",
        "|---|---|",
    ]
    rollback_target = entry.get("rollback_target")
    rollback_destination = entry.get("rollback_destination")
    original_release = entry.get("original_release")
    rows = [
        ("Git commit", entry.get("git_commit")),
        ("Actions run", f"#{entry['actions_run_id']}" if entry.get("actions_run_id") else None),
        ("Actions run URL", entry.get("actions_run_url")),
        ("Catalog", entry.get("catalog")),
        ("Operation", entry.get("operation")),
        ("Verifies Actions run", entry.get("verifies_run_id")),
        ("Requested source", entry.get("requested_source")),
        ("Requested snapshot", entry.get("requested_snapshot")),
        ("Staged snapshot", entry.get("snapshot_id")),
        ("Snapshot published", entry.get("snapshot_published_at")),
        ("Deployment", f"`{entry['web_deployment']}`" if entry.get("web_deployment") else None),
        ("Deployment status", entry.get("deployment_status")),
        ("Verification status", entry.get("verification_status")),
        ("Web published", entry.get("web_published_at")),
        ("Rollback target (previous active)", _rollback_text(rollback_target)),
        ("Rollback destination", _rollback_text(rollback_destination)),
        ("Original / restored release", _rollback_text(original_release) if original_release != rollback_target or rollback_destination else None),
        ("Observed active release", _rollback_text(entry.get("active_release"))),
        ("Controlled failure", entry.get("expected_failure")),
        ("Desired release SHA-256", entry.get("desired_release_identity")),
        ("Retained snapshots", ", ".join(entry.get("retained_snapshots", []))),
        ("Assets", entry.get("assets")),
        ("Raw size", f"{entry['raw_bytes']:,} bytes" if entry.get("raw_bytes") is not None else None),
        ("Estimated gzip", f"{entry['gzip_bytes']:,} bytes" if entry.get("gzip_bytes") else None),
        ("Reused assets", entry.get("reused_assets")),
        ("Capacity", _capacity_text(entry.get("capacity"))),
        ("Generation", f"{entry['generation_seconds']:.1f} s" if entry.get("generation_seconds") else None),
        ("Deployment duration", f"{entry['deployment_seconds']:.1f} s" if entry.get("deployment_seconds") is not None else None),
        ("Validation", entry.get("validation")),
    ]
    for label, value in rows:
        if value is None or value == "":
            continue
        lines.append(f"| {label} | {value} |")
    if entry.get("failure"):
        lines.append(f"| Failure | {entry['failure']} |")
    return "\n".join(lines)


def trend(base, limit=20_000):
    """Read records in publication order and report capacity movement."""
    entries = [json.loads(path.read_bytes()) for path in sorted(Path(base).glob("*.json"))]
    if not entries:
        return {"publications": 0}
    counts = [entry["assets"] for entry in entries]
    return {
        "publications": len(entries),
        "first_assets": counts[0],
        "latest_assets": counts[-1],
        "delta_assets": counts[-1] - counts[0],
        "latest_percent": round(counts[-1] / limit * 100, 2),
        "max_percent": round(max(counts) / limit * 100, 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    guard = commands.add_parser("check-env")
    guard.add_argument("environment", choices=ENVIRONMENTS)
    guard.add_argument("--catalog", required=True)
    guard.add_argument("--worker", required=True)
    events = commands.add_parser("trend")
    events.add_argument("records", type=Path)
    events.add_argument("--limit", type=int, default=20_000)
    args = parser.parse_args()
    if args.action == "check-env":
        print(json.dumps(check_environment(args.environment, args.catalog, args.worker)))
    else:
        print(json.dumps(trend(args.records, args.limit), indent=2))
