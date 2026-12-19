import hashlib
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import duckdb
from streamlit.testing.v1 import AppTest

from app.services.database import current_snapshot, pin_active_snapshot, query
from serving.download_snapshot import (
    EXPECTED_TABLES, MAX_MANIFEST_BYTES, REMOTE_ROOT, STATUS_TABLES,
    read_valid_manifest, remote_root, verify_snapshot,
)
from serving.snapshot_store import SYNC_LOCK, read_state, snapshot_lock, snapshot_root
from serving.sync_snapshot import sync_once


TABLE_QUERIES = {
    "town_hall_matchups": "select null::date as month_start_date, 'cwl' as war_type, 0 as scored_attacks",
    "dim_clan": "select 1::decimal(20,0) id_clan, '#CLAN' clan_tag",
    "dim_player": "select 1::decimal(20,0) id_player, '#PLAYER' player_tag",
    "fct_war_results": "select 1::decimal(20,0) id_clan, 1::decimal(20,0) id_cwl_war, null::decimal(20,0) id_normal_war",
    "fct_war_player_participation": "select 1::decimal(20,0) id_player",
    "fct_war_attacks": "select {attacker}::decimal(20,0) id_attacker from range({generation})",
}
SPARK_TYPES = {"VARCHAR": "string", "INTEGER": "integer", "DECIMAL(20,0)": "decimal(20,0)", "DATE": "date"}


class InterruptedStream(io.BytesIO):
    def read(self, size=-1):
        if self.tell():
            raise ConnectionError("Descarga interrumpida")
        return super().read(12)


class FakeVolume:
    def __init__(self):
        self.files = self
        self.contents = {}
        self.calls = []
        self.interrupt = None
        self.unavailable = False

    def download(self, path):
        self.calls.append(path)
        if self.unavailable:
            raise ConnectionError("Volumen no disponible")
        data = self.contents[path]
        stream = InterruptedStream(data) if path == self.interrupt else io.BytesIO(data)
        return SimpleNamespace(contents=stream)


def publish(volume, workspace, generation, *, attacker=1, catalog="pro_coc", status_tables=False):
    identifier = f"20261203T0857{generation:02d}Z-c895665d"
    volume_root = remote_root(catalog)
    prefix = f"{volume_root}/{identifier}"
    header = {
        "format_version": 1,
        "snapshot_id": identifier,
        "created_at_utc": f"2026-12-03T08:{generation:02d}:00+00:00",
        "catalog": catalog,
        "schema": "gold",
    }
    tables = {}
    with duckdb.connect(":memory:", config={"threads": 2}) as con:
        for table in sorted(EXPECTED_TABLES | (STATUS_TABLES if status_tables else set())):
            sql = TABLE_QUERIES.get(table, "select {generation} as generation")
            relation = con.sql(sql.format(attacker=attacker, generation=generation))
            file = workspace / f"{table}.parquet"
            relation.write_parquet(str(file))
            payload = file.read_bytes()
            volume.contents[f"{prefix}/{file.name}"] = payload
            tables[table] = {
                "file": file.name,
                "rows": generation if table == "fct_war_attacks" else 1,
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "delta_version": generation,
                "schema": {
                    "type": "struct",
                    "fields": [
                        {"name": name, "type": SPARK_TYPES[str(kind)], "nullable": True}
                        for name, kind in zip(relation.columns, relation.types)
                    ],
                },
            }
    manifest = dict(header, tables=tables, total_rows=sum(metadata["rows"] for metadata in tables.values()),
                    total_bytes=sum(metadata["size_bytes"] for metadata in tables.values()))
    volume.contents[f"{prefix}/manifest.json"] = json.dumps(manifest).encode()
    volume.contents[f"{volume_root}/latest.json"] = json.dumps(
        dict(header, status="ready", manifest=f"{identifier}/manifest.json"),
    ).encode()
    return identifier


class RecoveryManifestTests(unittest.TestCase):
    def test_thirteen_and_fifteen_table_manifests_are_supported_in_both_catalogs(self):
        identifier = "20261203T085701Z-c895665d"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for catalog, extra, accepted in (
                ("dev_coc", set(), True),
                ("dev_coc", STATUS_TABLES, True),
                ("pro_coc", set(), True),
                ("pro_coc", STATUS_TABLES, True),
                ("dev_coc", {"clan_tracking_status"}, False),
                ("pro_coc", {"clan_tracking_status"}, False),
                ("pro_coc", {"clan_recovery_status"}, False),
                ("pro_coc", {"unknown_table"}, False),
            ):
                with self.subTest(catalog=catalog, extra=extra):
                    tables = {
                        name: {"file": f"{name}.parquet", "rows": 0, "size_bytes": 1,
                               "delta_version": 0, "sha256": "0" * 64}
                        for name in EXPECTED_TABLES | extra
                    }
                    (root / "manifest.json").write_text(json.dumps({
                        "format_version": 1, "snapshot_id": identifier, "catalog": catalog,
                        "created_at_utc": "2026-12-03T08:57:01+00:00", "schema": "gold",
                        "tables": tables, "total_rows": 0, "total_bytes": len(tables),
                    }))
                    if accepted:
                        self.assertEqual(read_valid_manifest(root, identifier, catalog=catalog)["tables"], tables)
                    else:
                        with self.assertRaises(ValueError):
                            read_valid_manifest(root, identifier, catalog=catalog)

    def test_manifest_catalog_must_match_the_requested_catalog(self):
        identifier = "20261203T085701Z-c895665d"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tables = {
                name: {"file": f"{name}.parquet", "rows": 0, "size_bytes": 1,
                       "delta_version": 0, "sha256": "0" * 64}
                for name in EXPECTED_TABLES | STATUS_TABLES
            }
            for catalog in ("dev_coc", "pro_coc"):
                (root / "manifest.json").write_text(json.dumps({
                    "format_version": 1, "snapshot_id": identifier, "catalog": catalog,
                    "created_at_utc": "2026-12-03T08:57:01+00:00", "schema": "gold",
                    "tables": tables, "total_rows": 0, "total_bytes": len(tables),
                }))
                with self.subTest(catalog=catalog):
                    other = "pro_coc" if catalog == "dev_coc" else "dev_coc"
                    with self.assertRaisesRegex(ValueError, "snapshot de"):
                        read_valid_manifest(root, identifier, catalog=other)


class SnapshotSyncTests(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(workspace) / "serving"
        self.fixtures = Path(workspace)
        self.volume = FakeVolume()

    def publish(self, generation, **kwargs):
        return publish(self.volume, self.fixtures, generation, **kwargs)

    def sync(self, **kwargs):
        return sync_once(self.root, client=self.volume, **kwargs)

    def read(self):
        return read_state(self.root)

    def activate_next(self, generation):
        identifier = self.publish(generation)
        self.assertEqual(self.sync(), "updated")
        self.assertEqual(self.read().active_id, identifier)
        return identifier

    def assert_rejected(self, identifier, previous):
        with self.assertLogs("serving.sync_snapshot", level="ERROR"):
            self.assertEqual(self.sync(), "failed")
        failed = self.read()
        self.assertEqual(failed.active_id, previous.active_id)
        self.assertEqual(failed.last_sync_at, previous.last_sync_at)
        self.assertTrue(failed.sync_failed)
        self.assertFalse((self.root / identifier).exists())
        self.assertEqual(list(self.root.glob(".pending-*")), [])

    def test_first_start_without_data_and_recovery(self):
        with pin_active_snapshot(self.root) as (state, snapshot):
            self.assertIsNone(state.active_id)
            self.assertIsNone(snapshot)
        self.volume.unavailable = True
        with self.assertLogs("serving.sync_snapshot", level="ERROR"):
            self.assertEqual(self.sync(), "failed")
        self.assertTrue(self.read().sync_failed)
        self.assertIsNone(self.read().active_id)
        self.volume.unavailable = False
        with patch("serving.sync_snapshot.WorkspaceClient", return_value=self.volume) as factory:
            identifier = self.publish(1)
            self.assertEqual(sync_once(self.root), "updated")
            factory.assert_called_once_with()
        with pin_active_snapshot(self.root) as (state, snapshot):
            self.assertEqual(state.active_id, identifier)
            self.assertFalse(state.sync_failed)
            self.assertEqual(current_snapshot(), snapshot)
            self.assertEqual(query(snapshot, "select generation from dim_month").to_pylist(), [{"generation": 1}])
        self.assertIsNone(current_snapshot())

    def test_no_change_only_reads_latest_json(self):
        identifier = self.activate_next(1)
        self.volume.calls.clear()
        self.assertEqual(self.sync(), "unchanged")
        self.assertEqual(self.volume.calls, [f"{REMOTE_ROOT}/latest.json"])
        self.assertEqual(self.read().history, (identifier,))

    def test_dev_reads_its_volume_and_rejects_mixing_catalogs(self):
        public = self.activate_next(1)
        dev = self.publish(2, catalog="dev_coc")
        dev_root = self.fixtures / "dev-serving"
        self.volume.calls.clear()
        self.assertEqual(sync_once(dev_root, client=self.volume, catalog="dev_coc"), "updated")
        self.assertTrue(all(path.startswith(remote_root("dev_coc") + "/") for path in self.volume.calls))
        self.assertEqual(read_state(dev_root).active_id, dev)
        with self.assertRaisesRegex(ValueError, "otro catálogo"):
            self.sync(catalog="dev_coc")
        self.assertEqual(self.read().active_id, public)
        with patch.dict("os.environ", {"COC_SNAPSHOT_CATALOG": "pro_coc"}):
            with self.assertRaisesRegex(ValueError, "otro catálogo"), pin_active_snapshot(dev_root):
                pass
        with patch.dict("os.environ", {"COC_SNAPSHOT_CATALOG": "dev_coc"}, clear=True):
            self.assertEqual(snapshot_root().name, "snapshots-dev")
            with pin_active_snapshot(dev_root) as (_, snapshot):
                self.assertEqual(snapshot, dev_root / dev)

    def test_pro_sync_accepts_a_fifteen_table_snapshot(self):
        identifier = self.publish(1, status_tables=True)
        self.assertEqual(self.sync(), "updated")
        self.assertEqual(self.read().active_id, identifier)

    def test_incomplete_or_invalid_latest_is_rejected(self):
        self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        path = f"{REMOTE_ROOT}/latest.json"
        remote = json.loads(self.volume.contents[path])
        for payload in (
            b'{"status":',
            json.dumps(dict(remote, status="updating")).encode(),
            json.dumps(dict(remote, format_version=True)).encode(),
            json.dumps(dict(remote, catalog="dev_coc")).encode(),
            json.dumps(dict(remote, manifest="../manifest.json")).encode(),
        ):
            with self.subTest(payload=payload):
                self.volume.contents[path] = payload
                self.assert_rejected(identifier, previous)

    def test_invalid_manifest_is_rejected_before_downloading_tables(self):
        self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        path = f"{REMOTE_ROOT}/{identifier}/manifest.json"
        manifest = json.loads(self.volume.contents[path])
        manifest["tables"]["dim_clan"]["file"] = "../dim_clan.parquet"
        self.volume.contents[path] = json.dumps(manifest).encode()
        self.volume.calls.clear()
        self.assert_rejected(identifier, previous)
        self.assertEqual(self.volume.calls, [f"{REMOTE_ROOT}/latest.json", path])

    def test_corrupt_parquet_does_not_replace_valid_snapshot(self):
        self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        path = f"{REMOTE_ROOT}/{identifier}/dim_clan.parquet"
        self.volume.contents[path] = b"X" + self.volume.contents[path][1:]
        self.assert_rejected(identifier, previous)
        # Even with a correct checksum, a malformed Parquet fails analytical validation.
        manifest_path = f"{REMOTE_ROOT}/{identifier}/manifest.json"
        manifest = json.loads(self.volume.contents[manifest_path])
        manifest["tables"]["dim_clan"]["sha256"] = hashlib.sha256(self.volume.contents[path]).hexdigest()
        self.volume.contents[manifest_path] = json.dumps(manifest).encode()
        self.assert_rejected(identifier, previous)

    def test_oversized_download_stops_before_requesting_more_files(self):
        self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        prefix = f"{REMOTE_ROOT}/{identifier}"
        manifest_path = f"{prefix}/manifest.json"
        parquet_path = f"{prefix}/cwl_player_performance.parquet"
        manifest = self.volume.contents[manifest_path]
        self.volume.contents[manifest_path] = manifest + b" " * MAX_MANIFEST_BYTES
        self.volume.calls.clear()
        self.assert_rejected(identifier, previous)
        self.assertEqual(self.volume.calls, [f"{REMOTE_ROOT}/latest.json", manifest_path])

        self.volume.contents[manifest_path] = manifest
        self.volume.contents[parquet_path] += b"extra"
        self.volume.calls.clear()
        self.assert_rejected(identifier, previous)
        self.assertEqual(self.volume.calls, [f"{REMOTE_ROOT}/latest.json", manifest_path, parquet_path])

    def test_wrong_rows_and_missing_references_are_rejected(self):
        self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        path = f"{REMOTE_ROOT}/{identifier}/manifest.json"
        manifest = json.loads(self.volume.contents[path])
        manifest["tables"]["dim_clan"]["rows"] += 1
        manifest["total_rows"] += 1
        self.volume.contents[path] = json.dumps(manifest).encode()
        self.assert_rejected(identifier, previous)
        identifier = self.publish(3, attacker=99)
        self.assert_rejected(identifier, previous)

    def test_interrupted_download_then_retry(self):
        self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        self.volume.interrupt = f"{REMOTE_ROOT}/{identifier}/dim_clan.parquet"
        self.assert_rejected(identifier, previous)
        self.volume.interrupt = None
        self.assertEqual(self.sync(), "updated")
        self.assertEqual(self.read().active_id, identifier)
        self.assertFalse(self.read().sync_failed)

    def test_workspace_unavailable_keeps_previous_active(self):
        previous_id = self.activate_next(1)
        previous = self.read()
        identifier = self.publish(2)
        self.volume.unavailable = True
        self.assert_rejected(identifier, previous)
        self.assertTrue((self.root / previous_id).is_dir())

    def test_valid_local_snapshot_is_adopted_on_first_run_offline(self):
        identifier = self.publish(1)
        self.root.mkdir()
        snapshot = self.root / identifier
        snapshot.mkdir()
        for remote, content in self.volume.contents.items():
            if remote.startswith(f"{REMOTE_ROOT}/{identifier}/"):
                (snapshot / remote.rsplit("/", 1)[1]).write_bytes(content)
        self.volume.unavailable = True
        with self.assertLogs("serving.sync_snapshot", level="ERROR"):
            self.assertEqual(self.sync(), "failed")
        self.assertEqual(self.read().active_id, identifier)
        self.assertIsNone(self.read().last_sync_at)
        self.assertTrue(self.read().sync_failed)

    def test_writer_lock_skips_duplicate_downloads(self):
        self.publish(1)
        with snapshot_lock(self.root, SYNC_LOCK):
            self.assertEqual(self.sync(), "busy")
        self.assertEqual(self.volume.calls, [])

    def test_validation_finishes_before_definitive_directory_and_activation(self):
        first = self.activate_next(1)
        second = self.publish(2)

        def verify(staging, manifest):
            self.assertTrue(staging.name.startswith(".pending-"))
            self.assertFalse((self.root / second).exists())
            self.assertEqual(self.read().active_id, first)
            verify_snapshot(staging, manifest)

        with patch("serving.download_snapshot.verify_snapshot", side_effect=verify) as verify_spy:
            self.assertEqual(self.sync(), "updated")
            verify_spy.assert_called_once()
        self.assertEqual(self.read().active_id, second)

    def test_existing_streamlit_session_loads_new_snapshot_on_rerun(self):
        with patch.dict("os.environ", {"COC_SNAPSHOT_DIR": str(self.root)}):
            entrypoint = Path(__file__).resolve().parents[1] / "app" / "home.py"
            app = AppTest.from_file(entrypoint, default_timeout=15).run()
            self.assertFalse(app.exception)
            self.assertIn("Aún no hay datos para consultar", app.info[0].value)
            self.activate_next(1)
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("08:01 UTC" in caption.value for caption in app.caption))
            self.activate_next(2)
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("08:02 UTC" in caption.value for caption in app.caption))

    def test_parallel_readers_keep_their_version_during_activation_and_retention(self):
        first = self.activate_next(1)
        started = [Event(), Event()]
        finish = Event()

        def reader(index):
            with pin_active_snapshot(self.root) as (state, snapshot):
                self.assertEqual(state.active_id, first)
                self.assertEqual(snapshot, current_snapshot())
                started[index].set()
                if not finish.wait(10):
                    raise TimeoutError("La prueba no liberó el lector.")
                rows = query(snapshot, "select generation from dim_month").to_pylist()
                self.assertEqual(rows, [{"generation": 1}])

        with ThreadPoolExecutor(max_workers=2) as pool:
            readers = [pool.submit(reader, index) for index in range(2)]
            try:
                self.assertTrue(all(event.wait(5) for event in started))
                second = self.activate_next(2)
                third = self.activate_next(3)
                self.assertTrue((self.root / first).is_dir())
                with pin_active_snapshot(self.root) as (state, snapshot):
                    self.assertEqual(state.active_id, third)
                    self.assertEqual(query(snapshot, "select generation from dim_month").to_pylist(), [{"generation": 3}])
            finally:
                finish.set()
            for worker in readers:
                worker.result()
        self.assertEqual(self.sync(), "unchanged")
        self.assertEqual(self.read().history, (third, second))
        self.assertFalse((self.root / first).exists())
        self.assertTrue((self.root / second).is_dir())
