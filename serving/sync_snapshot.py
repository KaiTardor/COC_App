"""Synchronize the current Gold publication into a local snapshot store."""

import argparse
import json
import logging
import shutil
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import duckdb
from databricks.sdk import WorkspaceClient

from .download_snapshot import (
    download_snapshot, read_valid_manifest, remote_root, validate_header, verify_snapshot,
)
from .snapshot_store import (
    PRO_CATALOG, READERS_LOCK, SYNC_LOCK, read_json, read_state, setting, snapshot_catalog, snapshot_id, snapshot_lock,
    snapshot_root, utc_timestamp, write_state,
)


LOGGER = logging.getLogger(__name__)
LOCAL_VALIDATION_ERRORS = (OSError, ValueError, duckdb.Error)


def remote_publication(client, catalog):
    with client.files.download(f"{remote_root(catalog)}/latest.json").contents as source:
        payload = source.read(8193)
    if len(payload) > 8192:
        raise ValueError("latest.json supera el tamaño esperado.")
    index = json.loads(payload)
    if not isinstance(index, dict):
        raise ValueError("latest.json debe contener un objeto JSON.")
    identifier, _ = validate_header(index, catalog)
    if index.get("status") != "ready" or index.get("manifest") != f"{identifier}/manifest.json":
        raise ValueError("latest.json no referencia una publicación lista.")
    return identifier, index["created_at_utc"]


def recover_local(root, state, catalog):
    """On first run, verify the newest usable legacy snapshot before contacting Gold."""
    for path in sorted(root.iterdir(), reverse=True):
        try:
            snapshot_id(path.name)
        except ValueError:
            continue
        if not path.is_dir() or path.is_symlink():
            continue
        try:
            manifest = read_valid_manifest(path, path.name, catalog=catalog)
            verify_snapshot(path, manifest)
        except LOCAL_VALIDATION_ERRORS as error:
            LOGGER.warning("Snapshot local descartado (%s): %s", path.name, error)
            continue
        state = replace(state, history=(path.name,), published_at=manifest["created_at_utc"])
        write_state(root, state)
        return state
    return state


def stage_publication(root, client, identifier, published_at, catalog):
    destination = root / identifier
    if destination.exists():
        # A previous process may have stopped between the directory rename and activation.
        try:
            manifest = read_valid_manifest(destination, identifier, published_at, catalog=catalog)
            verify_snapshot(destination, manifest)
        except LOCAL_VALIDATION_ERRORS:
            LOGGER.warning("Se volverá a descargar la copia local no válida (%s).", identifier)
            destination.rename(root / f".retired-{uuid4().hex}")
        else:
            return
    download_snapshot(identifier, root=root, client=client, published_at=published_at, catalog=catalog)


def prune(root, state, retain):
    if len(state.history) <= retain:
        return
    with snapshot_lock(root, READERS_LOCK) as acquired:
        if not acquired:
            LOGGER.info("Retención aplazada: hay consultas en curso.")
            return
        for identifier in state.history[retain:]:
            path = root / identifier
            if path.exists():
                path.rename(root / f".retired-{uuid4().hex}")
        write_state(root, replace(state, history=state.history[:retain]))


def clear_temporary(root):
    # Only the writer creates these directories. Readers never use them.
    for pattern in (".pending-*", ".retired-*", ".state-*"):
        for path in root.glob(pattern):
            try:
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                LOGGER.warning("No se pudo limpiar un temporal de serving: %s", path.name)


def sync_once(root: Path, *, retain=2, client=None, catalog=PRO_CATALOG):
    """Run one check. Return updated, unchanged, busy or failed."""
    if retain < 2:
        raise ValueError("La retención mínima es de dos snapshots.")
    with snapshot_lock(root, SYNC_LOCK) as acquired:
        if not acquired:
            LOGGER.info("Se omite el ciclo: ya hay una sincronización en curso.")
            return "busy"

        state = read_state(root)
        if state.active_id:
            active_manifest = root / state.active_id / "manifest.json"
            if active_manifest.is_file() and read_json(active_manifest).get("catalog") != catalog:
                raise ValueError("El almacén local pertenece a otro catálogo. Usa un directorio separado.")
        clear_temporary(root)
        try:
            if not state.active_id:
                state = recover_local(root, state, catalog)
            if client is None:
                client = WorkspaceClient()
            identifier, published_at = remote_publication(client, catalog)
            changed = identifier != state.active_id
            if state.published_at:
                remote_time = utc_timestamp(published_at)
                active_time = utc_timestamp(state.published_at)
                if identifier in state.history[1:] or remote_time < active_time:
                    raise ValueError("La publicación remota es anterior al snapshot activo.")
                if not changed and remote_time != active_time:
                    raise ValueError("La fecha de una publicación activa cambió.")
            if changed or not (root / identifier).is_dir():
                stage_publication(root, client, identifier, published_at, catalog)
            new_state = replace(
                state,
                history=(identifier, *state.history) if changed else state.history,
                published_at=published_at,
                last_sync_at=datetime.now(timezone.utc).isoformat(),
                sync_failed=False,
            )
            write_state(root, new_state)
        except Exception as error:
            write_state(root, replace(state, sync_failed=True))
            LOGGER.error("Falló la sincronización de Gold (%s). Se conserva la última versión válida.", type(error).__name__)
            LOGGER.debug("Detalle del fallo de sincronización", exc_info=True)
            return "failed"

        try:
            prune(root, new_state, retain)
            clear_temporary(root)
        except OSError:
            LOGGER.warning("No se pudo completar la retención; se reintentará en otro ciclo.", exc_info=True)
        LOGGER.info("Snapshot %s: %s.", "activado" if changed else "sin cambios", identifier)
        return "updated" if changed else "unchanged"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Comprobar una vez y salir")
    parser.add_argument("--verbose", action="store_true", help="Mostrar detalles operativos solo en la consola")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    interval = setting("COC_SYNC_INTERVAL_SECONDS", 300)
    retain = setting("COC_SNAPSHOT_RETENTION", 2, minimum=2)
    root = snapshot_root()
    catalog = snapshot_catalog()

    try:
        while True:
            try:
                result = sync_once(root, retain=retain, catalog=catalog)
            except (OSError, ValueError) as error:
                LOGGER.error("No se pudo acceder al almacén local (%s).", error)
                result = "failed"
            if args.once:
                return int(result == "failed")
            time.sleep(interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
