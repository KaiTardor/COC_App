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


def summary(entry):
    """GitHub Actions summary; public-safe fields only."""
    state = "Failed" if entry.get("failure") else "Succeeded"
    lines = [
        f"## Web publication · {entry['environment']}", "",
        f"**{state}**", "",
        "| Field | Value |", "|---|---|",
        f"| Snapshot | `{entry['snapshot_id']}` |",
        f"| Snapshot published | {entry['snapshot_published_at']} |",
        f"| Deployment | `{entry['web_deployment']}` |",
        f"| Web published | {entry['web_published_at']} |",
        f"| Assets | {entry['assets']:,} |",
        f"| Estimated gzip | {entry['gzip_bytes']:,} bytes |",
        f"| Reused assets | {entry['reused_assets']:,} |",
        f"| Generation | {entry['generation_seconds']:.1f} s |",
        f"| Deployment | {entry['deployment_seconds']:.1f} s |",
        f"| Validation | {entry['validation']} |",
    ]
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
