"""Verify an already deployed DEV release using evidence from its publish run."""

import argparse
import hashlib
import re
from pathlib import Path
from uuid import UUID

from web.ci.live_dev import fetch, hosted_manifest, observe_release
from web.dev_release import HASH, SNAPSHOT, canonical, load


def verify(evidence, run_id, output):
    record = load(evidence / "publication-record.json")
    (stage_path,) = evidence.rglob("stage-report.json")
    stage = load(stage_path)
    if (
        record["actions_run_id"] != run_id or record["environment"] != "dev"
        or record["catalog"] != "dev_coc" or record["operation"] != "publish"
        or record["requested_snapshot"] != stage["snapshot_id"]
        or record["desired_release_identity"] != stage["release_identity"]
        or not re.fullmatch(SNAPSHOT, stage["snapshot_id"])
        or any(not re.fullmatch(HASH, stage[key]) for key in ("manifest_sha256", "release_identity"))
    ):
        raise ValueError("Expected matching evidence from a DEV publish run")
    expected = {key: stage[key] for key in ("snapshot_id", "manifest_sha256", "release_identity")}
    expected["web_deployment"] = str(UUID(record["web_deployment"]))

    before = observe_release(expected)
    rollback = record["rollback_target"] or {}
    for identifier in stage["retained"]:
        data, manifest = hosted_manifest(identifier)
        known = expected if identifier == expected["snapshot_id"] else rollback
        if identifier == known.get("snapshot_id") and hashlib.sha256(data).hexdigest() != known["manifest_sha256"]:
            raise ValueError(f"Hosted manifest does not match the recorded hash: {identifier}")
        fetch(f"blobs/{manifest['global']}.json")
    after = observe_release(expected)
    output.mkdir(parents=True, exist_ok=True)
    for name, value in (
        ("stage-report.json", stage),
        ("active-before.json", before),
        ("active-after.json", after),
        ("verification-source.json", {"run_id": run_id, "rollback_target": record["rollback_target"]}),
    ):
        (output / name).write_bytes(canonical(value))
    print(f"Verified the active DEV tuple and retained snapshots without redeploying: {after}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    verify(args.evidence, args.run_id, args.out)
