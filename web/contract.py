"""Local artifact writer and instrumented reader for the public contract."""

import gzip
import hashlib
import json
import math
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from serving.validate_snapshot import validate_snapshot


VERSION = 1
ASSET_LIMIT = 25 * 1024**2
# Un solo blob leído desde el móvil no debe superar este tamaño comprimido.
MOBILE_BLOB_GZIP_LIMIT = 300 * 1024


def json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(type(value))


def encode(value):
    return json.dumps(value, default=json_value, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def slot(key, count):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big") % count


def pinned_snapshot(root, snapshot_id):
    if not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{8}", snapshot_id):
        raise ValueError("Invalid snapshot ID")
    snapshot = root / snapshot_id
    gold = json.loads((snapshot / "manifest.json").read_bytes())
    if (gold["snapshot_id"] != snapshot_id or gold["format_version"] != 1
            or gold["catalog"] not in {"dev_coc", "pro_coc"}):
        raise ValueError("Snapshot ID, catalogue, or Gold format mismatch")
    for metadata in gold["tables"].values():
        file = snapshot / metadata["file"]
        if (file.resolve().parent != snapshot.resolve()
                or file.stat().st_size != metadata["size_bytes"]
                or digest(file) != metadata["sha256"]):
            raise ValueError(f"Invalid source file: {file.name}")
    validate_snapshot(snapshot, gold)
    return snapshot, gold


class Writer:
    def __init__(self, root):
        self.root = root
        self.files = {}

    def write(self, name, value):
        return self.write_bytes(name, encode(value))

    def write_bytes(self, name, data):
        if len(data) > ASSET_LIMIT:
            raise ValueError(f"Asset exceeds 25 MiB: {name}")
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        self.files[name] = {
            "bytes": len(data),
            "gzip_bytes": len(gzip.compress(data, compresslevel=6, mtime=0)),
            "sha256": hashlib.sha256(data).hexdigest(),
        }

    def buckets(self, prefix, entries, count):
        buckets = [{} for _ in range(count)]
        for key, value in entries:
            buckets[slot(key, count)][key] = value
        # Empty buckets are intentional: no negative lookup returns the SPA HTML.
        for index, bucket in enumerate(buckets):
            self.write(f"{prefix}/{index}.json", dict(sorted(bucket.items())))


class Reader:
    """Model a cold browser action: count each distinct asset requested once."""

    def __init__(self, root, sizes):
        self.root = Path(root)
        self.sizes = sizes
        self.cache = {}
        self.bytes = 0

    def get(self, name):
        if name not in self.cache:
            data = (self.root / name).read_bytes()
            self.bytes += self.sizes[name]["gzip_bytes"]
            self.cache[name] = json.loads(data)
        return self.cache[name]

    def bucket(self, prefix, key, count, default=None):
        return self.get(f"{prefix}/{slot(key, count)}.json").get(key, default)


def distribution(values):
    values = sorted(values)
    return {
        "total": sum(values), "files": len(values),
        "mean": round(sum(values) / len(values)),
        "p95": values[math.ceil(0.95 * len(values)) - 1],
        "max": values[-1],
    }


def verify(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    inventory = (root / "inventory.json").read_bytes()
    if hashlib.sha256(inventory).hexdigest() != manifest["inventory_sha256"]:
        raise ValueError("Inventory digest mismatch")
    files = json.loads(inventory)
    actual = {file.relative_to(root).as_posix() for file in root.rglob("*") if file.is_file()}
    if actual != set(files) | {"manifest.json", "inventory.json"}:
        raise ValueError("Unexpected or missing public artifacts")
    for name, metadata in files.items():
        file = root / name
        if file.stat().st_size != metadata["bytes"] or digest(file) != metadata["sha256"]:
            raise ValueError(f"Invalid public artifact: {name}")
    return manifest
