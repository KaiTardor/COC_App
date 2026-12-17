"""Assemble two verified versions for one environment, without deploying them."""

import argparse
import gzip
import json
import shutil
import tempfile
from pathlib import Path

from .contract import digest, encode, verify
from .scale import FILES_LIMIT, FRONTEND_RESERVE


def assemble(current, previous, out):
    packages = [json.loads((build / "build-report.json").read_bytes())
                for build in (current, previous)]
    new, old = packages
    if new["local_catalog"] != old["local_catalog"] or new["snapshot_id"] <= old["snapshot_id"]:
        raise ValueError("Versions must be ordered and from the same catalogue")
    if out.exists():
        raise FileExistsError(out)
    paths = [build / report["snapshot_id"] for build, report in zip((current, previous), packages)]
    manifests = [verify(path) for path in paths]
    if any(path.name != manifest["snapshot_id"] for path, manifest in zip(paths, manifests)):
        raise ValueError("Package path does not match the manifest")
    if manifests[0]["format_version"] != manifests[1]["format_version"]:
        raise ValueError("This POC only pairs matching public formats")

    pointer = encode({
        "format_version": manifests[0]["format_version"],
        "snapshot_id": paths[0].name,
        "manifest_sha256": digest(paths[0] / "manifest.json"),
    })
    count = 1 + sum(report["package"]["bytes"]["files"] for report in packages)
    if count + FRONTEND_RESERVE > FILES_LIMIT:
        raise ValueError("Two versions and the frontend reserve exceed Static Assets")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".clan-pair-") as work:
        data = Path(work) / "data"
        for path in paths:
            shutil.copytree(path, data / path.name)
            verify(data / path.name)
        (data / "current.json").write_bytes(pointer)
        data.rename(out)
    return {
        "snapshots": [path.name for path in paths],
        "files": count, "files_with_frontend_reserve": count + FRONTEND_RESERVE,
        "bytes": len(pointer) + sum(report["package"]["bytes"]["total"] for report in packages),
        "gzip_bytes": len(gzip.compress(pointer, mtime=0)) +
        sum(report["package"]["gzip_bytes"]["total"] for report in packages),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(encode(assemble(args.current, args.previous, args.out)).decode())
