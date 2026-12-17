"""Exercise a real rollback and restoration in the approved DEV workflow."""

import argparse
import os
import re
import subprocess
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID

from web.ci.live_dev import WRANGLER, WRANGLER_CONFIG, active_version, fetch, hosted_manifest, observe
from web.dev_release import HASH, SNAPSHOT, canonical, load


def activate(version):
    subprocess.run([*WRANGLER, "rollback", version, "--yes", "--config", str(WRANGLER_CONFIG),
                    "--message", os.environ.get("ROLLBACK_MESSAGE", "Approved DEV rollback and restoration trial")], check=True, timeout=120)


def verify(expected):
    deadline = monotonic() + 120
    while monotonic() < deadline:
        try:
            current = observe()
            if all(current[key] == value for key, value in expected.items()):
                _, manifest = hosted_manifest(current["snapshot_id"])
                fetch(f"blobs/{manifest['global']}.json")
                return current
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f"Waiting for verification: {type(error).__name__}", flush=True)
        sleep(5)
    raise RuntimeError(f"Release did not converge to Worker {expected['web_deployment']}")


def trial(original, target, evidence):
    if original["web_deployment"] == target["web_deployment"]:
        raise ValueError("Rollback target is already active")
    if observe() != original:
        raise ValueError("DEV changed after the initial observation")
    try:
        activate(target["web_deployment"])
        evidence["rolled_back"] = verify(target)
    finally:
        active = active_version()
        if active == target["web_deployment"]:
            activate(original["web_deployment"])
        elif active != original["web_deployment"]:
            raise RuntimeError(f"Unexpected active version {active}; restoration needs operator review")
        evidence["restored"] = verify(original)


if __name__ == "__main__":
    expected_workflow = os.environ.get("EXPECTED_WORKFLOW", "web-publication-dev")
    expected_ref = os.environ.get("EXPECTED_REF", "refs/heads/experiment/web-serving-poc")
    if (os.environ.get("GITHUB_ACTIONS"), os.environ.get("GITHUB_REF"), os.environ.get("GITHUB_WORKFLOW")) != (
        "true", expected_ref, expected_workflow
    ):
        raise SystemExit(f"Rollback requires the protected {expected_workflow} workflow on {expected_ref}")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, type=UUID)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(SNAPSHOT, args.snapshot) or not re.fullmatch(HASH, args.manifest_sha256):
        parser.error("Provide the recorded rollback snapshot and manifest SHA-256")
    target = {
        "snapshot_id": args.snapshot, "web_deployment": str(args.version),
        "manifest_sha256": args.manifest_sha256,
    }
    original = load(args.before)
    evidence = {"before": original, "rollback_target": target}
    try:
        trial(original, target, evidence)
    finally:
        args.output.write_bytes(canonical(evidence))
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            print("### Rollback and restoration\n\n```json\n"
                  + canonical(evidence).decode() + "\n```", file=summary)
