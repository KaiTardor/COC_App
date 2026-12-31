import hashlib
import json
import subprocess

DEV_URL = "https://dev.clanreport.workers.dev"


def read_json(path: str, expected_hash: str | None = None):
    payload = subprocess.check_output(
        ["curl", "-fsS", "--max-time", "20", f"{DEV_URL}/{path}"]
    )
    if expected_hash is not None:
        actual_hash = hashlib.sha256(payload).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(f"El hash no coincide para {path}")
    return json.loads(payload)


def read_blob(address: str):
    return read_json(f"blobs/{address}.json", expected_hash=address)


def read_manifest() -> dict:
    pointer = read_json("current.json")
    snapshot_id = pointer["snapshot_id"]
    manifest = read_json(
        f"versions/{snapshot_id}.json", expected_hash=pointer["sha256"]
    )
    if manifest["snapshot_id"] != snapshot_id:
        raise ValueError("El puntero y el manifiesto indican snapshots distintos")
    return manifest


def read_clan_history(
    tag: str, *, manifest: dict | None = None
) -> tuple[str, list[dict]]:
    if manifest is None:
        manifest = read_manifest()

    directory = read_blob(manifest["profiles"]["history/clan"])
    tag_hash = hashlib.sha256(tag.encode("utf-8")).digest()
    bucket_index = int.from_bytes(tag_hash[:4], "big") % len(directory)
    bucket = read_blob(directory[bucket_index])

    fields = manifest["history_fields"]["clan"]
    rows = [dict(zip(fields, row, strict=True)) for row in bucket.get(tag, [])]
    return manifest["snapshot_id"], rows


def read_clan_attacks(tag: str, *, manifest: dict) -> list[dict]:
    address, encoding, fields = manifest["public_views"]["clan-attacks"]
    if encoding != 2:
        raise ValueError(f"Formato inesperado para clan-attacks: {encoding}")

    directory = read_blob(address)
    tag_hash = hashlib.sha256(tag.encode("utf-8")).digest()
    bits = f"{int.from_bytes(tag_hash, 'big'):0256b}"

    for length in range(len(bits) + 1):
        prefix = bits[:length]
        if prefix in directory:
            rows = read_blob(directory[prefix]).get(tag, [])
            return [dict(zip(fields, row, strict=True)) for row in rows]

    return []