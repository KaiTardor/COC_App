"""Descarga y verifica snapshots analíticos de Databricks."""

import argparse
import hashlib
import json
import re
import shutil

from pathlib import Path
from uuid import uuid4

from databricks.sdk import WorkspaceClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_ROOT = PROJECT_ROOT / "data" / "snapshots"

REMOTE_ROOT = "/Volumes/pro_coc/serving/snapshots"

EXPECTED_TABLES = {
    "dim_clan",
    "dim_player",
    "dim_month",
    "dim_division",
    "dim_cwl_group",
    "fct_war_results",
    "fct_war_attacks",
    "fct_war_player_participation",
    "cwl_player_performance",
    "cwl_round_performance",
    "player_war_performance",
    "town_hall_matchups",
    "war_format_comparison",
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(
            stream, "sha256"
        ).hexdigest()


def download(client, remote, local):

    with client.files.download(remote).contents as source:
        with local.open("wb") as target:
            shutil.copyfileobj(source, target)


def verify_file(path, metadata):

    if path.stat().st_size != metadata["size_bytes"]:
        raise ValueError(f"Tamaño incorrecto: {path.name}")

    if sha256(path) != metadata["sha256"]:
        raise ValueError(f"Hash incorrecto: {path.name}")


def download_snapshot(snapshot_id):

    if not re.fullmatch(
        r"\d{8}T\d{6}Z-[a-f0-9]{8}",
        snapshot_id,
    ):
        raise ValueError("Identificador de snapshot no válido")

    client = WorkspaceClient()

    DATA_ROOT.mkdir(parents=True, exist_ok=True)

    remote = f"{REMOTE_ROOT}/{snapshot_id}"

    destination = DATA_ROOT / snapshot_id

    temporary = DATA_ROOT / f".pending-{uuid4().hex}"

    if destination.exists():
        raise FileExistsError(destination)

    temporary.mkdir()

    try:

        manifest_path = temporary / "manifest.json"

        download(
            client,
            f"{remote}/manifest.json",
            manifest_path,
        )

        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )

        assert manifest["snapshot_id"] == snapshot_id
        assert manifest["format_version"] == 1
        assert manifest["catalog"] == "pro_coc"
        assert manifest["schema"] == "gold"
        assert set(manifest["tables"]) == EXPECTED_TABLES

        for table, metadata in manifest["tables"].items():

            filename = metadata["file"]

            assert filename == f"{table}.parquet"

            local = temporary / filename

            download(
                client,
                f"{remote}/{filename}",
                local,
            )

            verify_file(local, metadata)

            print(
                f"OK | {table:32} | "
                f"{local.stat().st_size / 1024**2:.2f} MiB",
                flush=True,
            )

        temporary.rename(destination)

    except Exception:

        shutil.rmtree(
            temporary,
            ignore_errors=True,
        )

        raise

    print("\nSnapshot descargado y verificado.")
    print("Destino:", destination)

    return destination


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--snapshot",
        required=True,
    )

    args = parser.parse_args()

    download_snapshot(args.snapshot)


if __name__ == "__main__":
    main()
