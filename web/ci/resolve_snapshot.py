"""Resolve the newest Gold snapshot and the locally retained predecessor."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from databricks.sdk import WorkspaceClient

from serving.sync_snapshot import remote_publication
from web.ops import SNAPSHOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default="dev_coc")
    parser.add_argument("--source", default="latest", help="latest or a pinned snapshot ID")
    parser.add_argument("--root", type=Path, default=Path(os.environ.get("CLAN_SNAPSHOT_ROOT", "data/snapshots-dev")))
    args = parser.parse_args()
    if args.source == "latest":
        identifier, published_at = remote_publication(WorkspaceClient(), args.catalog)
    elif SNAPSHOT.fullmatch(args.source):
        identifier, published_at = args.source, ""
    else:
        parser.error("--source must be latest or a valid snapshot ID")
    local = sorted((path.name for path in args.root.iterdir() if path.is_dir() and not path.name.startswith(".")),
                   reverse=True) if args.root.is_dir() else []
    previous = next((name for name in local if name != identifier), "")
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
