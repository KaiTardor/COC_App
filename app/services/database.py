"""Acceso analítico a los snapshots de Gold."""

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import duckdb

from serving.snapshot_store import READERS_LOCK, read_json, read_state, snapshot_catalog, snapshot_lock

_pinned_snapshot: ContextVar[Path | None] = ContextVar("pinned_snapshot", default=None)


@contextmanager
def pin_active_snapshot(root):
    """Resolve the active pointer once and protect the run from retention."""
    with snapshot_lock(root, READERS_LOCK, shared=True, wait=True):
        state = read_state(root)
        snapshot = root / state.active_id if state.active_id else None
        if snapshot is not None:
            manifest = snapshot / "manifest.json"
            if not manifest.is_file():
                snapshot = None
            elif read_json(manifest).get("catalog") != snapshot_catalog():
                raise ValueError("El snapshot activo pertenece a otro catálogo.")
        token = _pinned_snapshot.set(snapshot)
        try:
            yield state, snapshot
        finally:
            _pinned_snapshot.reset(token)


def current_snapshot():
    return _pinned_snapshot.get()


@contextmanager
def connection(snapshot):

    manifest = read_json(snapshot / "manifest.json")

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
