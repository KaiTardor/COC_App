"""Compare content-addressed asset families over complete retained snapshot pairs."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .optimize import load


def family(route):
    parts = route.split("/")
    if parts[0] == "retained":
        return "retained/" + "/".join(parts[1:3])
    if parts[0] == "search":
        return "/".join(parts[:3]) if parts[1] in ("clan", "player") else "/".join(parts[:2])
    return "/".join(parts[:2])


def measure(publications):
    files = {}
    by_family = defaultdict(set)
    for path in publications:
        report = load(path / "report.json")
        files.update(report["files"])
        for route, address in report["routes"].items():
            by_family[family(route)].add(address)
    return {
        "unique_blobs": len(files),
        "family": {
            group: {
                "paths": len(addresses),
                "raw": sum(files[key][0] for key in addresses),
                "gzip": sum(files[key][1] for key in addresses),
                "max_raw": max(files[key][0] for key in addresses),
                "max_gzip": max(files[key][1] for key in addresses),
            }
            for group, addresses in sorted(by_family.items())
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("publications", type=Path, nargs=2)
    args = parser.parse_args()
    print(json.dumps(measure(args.publications), indent=2))
