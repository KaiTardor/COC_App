"""Acceso analítico a los snapshots de Gold."""

import json

from contextlib import contextmanager
from pathlib import Path

import duckdb


PROJECT_ROOT = Path(__file__).resolve().parents[2]

SNAPSHOTS_ROOT = PROJECT_ROOT / "data" / "snapshots"


def latest_snapshot():

    candidates = []

    for path in SNAPSHOTS_ROOT.glob("*/manifest.json"):

        if path.parent.name.startswith("."):
            continue

        manifest = json.loads(
            path.read_text(encoding="utf-8")
        )

        if manifest["catalog"] != "pro_coc":
            continue

        candidates.append((
            manifest["created_at_utc"],
            path.parent,
        ))

    if not candidates:
        raise FileNotFoundError(
            "No hay snapshots disponibles."
        )

    return max(candidates)[1]


def read_manifest(snapshot):

    return json.loads(
        (snapshot / "manifest.json").read_text(
            encoding="utf-8"
        )
    )


@contextmanager
def connection(snapshot):

    manifest = read_manifest(snapshot)

    con = duckdb.connect(":memory:")

    try:

        con.execute("SET threads = 2").fetchall()

        for table, metadata in manifest["tables"].items():

            path = snapshot / metadata["file"]

            if not path.is_file():
                raise FileNotFoundError(path)

            con.read_parquet(
                str(path)
            ).create_view(table)

        yield con

    finally:

        con.close()


def query(snapshot, sql, parameters=None):

    with connection(snapshot) as con:

        return con.sql(sql, params=parameters or []).to_arrow_table()
