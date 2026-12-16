"""Repartition an existing adaptive view without re-querying Gold or changing its rows."""

import argparse
import os
import shutil
import tempfile
from pathlib import Path

from .contract import encode
from .optimize import Blobs, load


def repartition(source, target, name, raw_kib):
    if target.exists():
        raise FileExistsError(target)
    manifest = load(source / "version.json")
    report = load(source / "report.json")
    address, encoding, *fields = manifest["public_views"][name]
    if encoding != 2 or not 1 <= raw_kib <= 512:
        raise ValueError("Require an adaptive view and a raw size target of 1–512 KiB")
    routes = report["routes"]
    prefix = f"views/{name}"
    replaced = {route for route in routes if route == prefix or route.startswith(prefix + "/")}
    obsolete = {routes.pop(route) for route in replaced} - set(routes.values())
    directory = load(source / "blobs" / f"{address}.json")
    values = {}
    for leaf in directory.values():
        rows = load(source / "blobs" / f"{leaf}.json")
        if values.keys() & rows.keys():
            raise ValueError(f"Duplicated key in the {name} view")
        values.update(rows)
    with tempfile.TemporaryDirectory(prefix=".repartition-", dir=target.parent) as temp:
        out = Path(temp) / "output"
        blobs = Blobs(out)
        digest = blobs.adaptive(prefix, values, raw_kib * 1024)
        manifest["public_views"][name] = [digest, encoding, *fields]
        for key in obsolete:
            del report["files"][key]
        for key in report["files"].keys() - blobs.files.keys():
            path = out / "blobs" / f"{key}.json"
            original = source / "blobs" / path.name
            try:
                os.link(original, path)
            except OSError:
                shutil.copyfile(original, path)
        report["files"].update(blobs.files)
        report["routes"].update(blobs.routes)
        report["repartitioned_view"] = {"name": name, "raw_target_kib": raw_kib, "paths": len(blobs.files),
                                        "max_gzip_bytes": max(size[1] for size in blobs.files.values())}
        (out / "version.json").write_bytes(encode(manifest))
        (out / "report.json").write_bytes(encode(report))
        out.rename(target)
    return report["repartitioned_view"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("view")
    parser.add_argument("--raw-kib", required=True, type=int)
    args = parser.parse_args()
    print(repartition(args.source, args.target, args.view, args.raw_kib))
