"""Resolve the requested DEV Gold snapshot and a verified older publication."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

from serving.download_snapshot import MAX_MANIFEST_BYTES, download, read_valid_manifest, remote_root
from serving.sync_snapshot import remote_publication
from web.ci.live_dev import hosted_manifest
from web.ops import SNAPSHOT


def predecessor(client, catalog, desired, active):
    root = remote_root(catalog)
    if active > desired:
        raise ValueError("An older source cannot replace the active DEV snapshot; use the approved rollback procedure")
    if active and SNAPSHOT.fullmatch(active) and active < desired:
        return active  # This known-live snapshot must pass full Gold download validation.
    candidates = sorted({
        item.name for item in client.files.list_directory_contents(root)
        if item.is_directory and SNAPSHOT.fullmatch(item.name or "") and item.name < desired
    }, reverse=True)
    fallback = None
    for candidate in candidates:
        with tempfile.TemporaryDirectory(prefix="dev-gold-manifest-") as directory:
            path = Path(directory)
            try:
                download(client, f"{root}/{candidate}/manifest.json", path / "manifest.json",
                         max_bytes=MAX_MANIFEST_BYTES)
                read_valid_manifest(path, candidate, catalog=catalog)
            except (NotFound, ValueError):
                continue
        if hosted_manifest(candidate, optional=True)[1] is not None:
            return candidate
        fallback = fallback or candidate
    if fallback:
        return fallback
    raise ValueError(f"No valid older DEV Gold snapshot for {desired}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="latest", help="latest or a pinned snapshot ID")
    parser.add_argument("--active", type=Path, required=True, help="Captured active DEV publication evidence")
    args = parser.parse_args()
    catalog = "dev_coc"
    client = WorkspaceClient()
    if args.source == "latest":
        identifier, published_at = remote_publication(client, catalog)
    elif SNAPSHOT.fullmatch(args.source):
        identifier, published_at = args.source, ""
    else:
        parser.error("--source must be latest or a valid snapshot ID")
    active = json.loads(args.active.read_bytes())["snapshot_id"]
    previous = predecessor(client, catalog, identifier, active)
    github = Path(os.environ["GITHUB_OUTPUT"]) if "GITHUB_OUTPUT" in os.environ else None
    values = {"id": identifier, "published_at": published_at, "previous": previous}
    if github:
        with github.open("a", encoding="utf-8") as stream:
            for key, value in values.items():
                stream.write(f"{key}={value}\n")
    else:
        print(json.dumps(values))


if __name__ == "__main__":
    main()
