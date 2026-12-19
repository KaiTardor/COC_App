"""Download and validate immutable Gold snapshots from Databricks."""

import argparse
import hashlib
import re
import tempfile
from pathlib import Path

from databricks.sdk import WorkspaceClient

if __package__:
    from .snapshot_store import PRO_CATALOG, SYNC_LOCK, read_json, snapshot_catalog, snapshot_id, snapshot_lock, snapshot_root, utc_timestamp
    from .validate_snapshot import validate_snapshot
else:  # Keep direct script execution compatible.
    from snapshot_store import PRO_CATALOG, SYNC_LOCK, read_json, snapshot_catalog, snapshot_id, snapshot_lock, snapshot_root, utc_timestamp
    from validate_snapshot import validate_snapshot


def remote_root(catalog):
    return f"/Volumes/{catalog}/serving/snapshots"


REMOTE_ROOT = remote_root(PRO_CATALOG)
MAX_MANIFEST_BYTES = 256 * 1024
EXPECTED_TABLES = {
    "dim_clan", "dim_player", "dim_month", "dim_division", "dim_cwl_group",
    "fct_war_results", "fct_war_attacks", "fct_war_player_participation",
    "cwl_player_performance", "cwl_round_performance", "player_war_performance",
    "town_hall_matchups", "war_format_comparison",
}
DEV_STATUS_TABLES = {"clan_tracking_status", "clan_recovery_status"}


def validate_header(document, catalog=PRO_CATALOG):
    if type(document.get("format_version")) is not int or document["format_version"] != 1:
        raise ValueError("Versión de formato de snapshot no admitida.")
    if document.get("catalog") != catalog or document.get("schema") != "gold":
        raise ValueError(f"Se esperaba un snapshot de {catalog}.gold.")
    return snapshot_id(document.get("snapshot_id")), utc_timestamp(document.get("created_at_utc"))


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(client, remote, local, *, max_bytes):
    with client.files.download(remote).contents as source, local.open("xb") as target:
        remaining = max_bytes
        while chunk := source.read(min(1024 * 1024, remaining + 1)):
            if len(chunk) > remaining:
                raise ValueError(f"La descarga supera el tamaño permitido: {local.name}")
            target.write(chunk)
            remaining -= len(chunk)


def verify_file(path, metadata):
    if path.stat().st_size != metadata["size_bytes"]:
        raise ValueError(f"Tamaño incorrecto: {path.name}")
    if sha256(path) != metadata["sha256"]:
        raise ValueError(f"Hash incorrecto: {path.name}")


def read_valid_manifest(directory, expected_id, published_at=None, *, catalog=PRO_CATALOG):
    manifest = read_json(directory / "manifest.json")
    identifier, created_at = validate_header(manifest, catalog)
    if identifier != expected_id or (published_at is not None and created_at != utc_timestamp(published_at)):
        raise ValueError("El manifiesto no coincide con la publicación solicitada.")

    tables = manifest.get("tables")
    allowed = [EXPECTED_TABLES]
    if catalog == "dev_coc":
        allowed.append(EXPECTED_TABLES | DEV_STATUS_TABLES)
    if not isinstance(tables, dict) or set(tables) not in allowed:
        raise ValueError("Conjunto de tablas de Gold no válido para el catálogo.")

    for table, metadata in tables.items():
        if not isinstance(metadata, dict) or metadata.get("file") != f"{table}.parquet":
            raise ValueError(f"Nombre de Parquet no válido para {table}.")
        for field in ("rows", "delta_version", "size_bytes"):
            minimum = 1 if field == "size_bytes" else 0
            if type(metadata.get(field)) is not int or metadata[field] < minimum:
                raise ValueError(f"{field} no válido para {table}.")
        digest = metadata.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError(f"SHA-256 no válido para {table}.")

    for total, field in (("total_rows", "rows"), ("total_bytes", "size_bytes")):
        if type(manifest.get(total)) is not int or manifest[total] != sum(
            metadata[field] for metadata in tables.values()
        ):
            raise ValueError(f"{total} no coincide con los metadatos de las tablas.")
    return manifest


def verify_snapshot(directory, manifest):
    for metadata in manifest["tables"].values():
        verify_file(directory / metadata["file"], metadata)
    validate_snapshot(directory, manifest)


def download_snapshot(identifier, *, root, client, published_at=None, catalog=PRO_CATALOG):
    """Stage a publication. The caller must hold the writer lock for this root."""
    snapshot_id(identifier)
    destination = root / identifier
    if destination.exists():
        raise FileExistsError(destination)

    remote = f"{remote_root(catalog)}/{identifier}"
    with tempfile.TemporaryDirectory(dir=root, prefix=".pending-") as directory:
        staging = Path(directory)
        download(client, f"{remote}/manifest.json", staging / "manifest.json", max_bytes=MAX_MANIFEST_BYTES)
        manifest = read_valid_manifest(staging, identifier, published_at, catalog=catalog)
        for metadata in manifest["tables"].values():
            filename = metadata["file"]
            download(client, f"{remote}/{filename}", staging / filename, max_bytes=metadata["size_bytes"])

        verify_snapshot(staging, manifest)
        staging.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, help="Identificador de la publicación de Gold")
    args = parser.parse_args()
    root = snapshot_root()

    with snapshot_lock(root, SYNC_LOCK) as acquired:
        if not acquired:
            parser.exit(1, "Ya hay una sincronización en curso.\n")
        destination = download_snapshot(args.snapshot, root=root, client=WorkspaceClient(), catalog=snapshot_catalog())
    print(f"Snapshot descargado y validado: {destination}")


if __name__ == "__main__":
    main()
