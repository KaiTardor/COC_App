"""Local snapshot configuration, locks and atomic publication state."""

import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path


DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "data" / "snapshots"
PRO_CATALOG = "pro_coc"
DEV_CATALOG = "dev_coc"
STATE_FILE = ".serving-state.json"
SYNC_LOCK = ".sync.lock"
READERS_LOCK = ".readers.lock"


def snapshot_root():
    default = DEFAULT_ROOT if snapshot_catalog() == PRO_CATALOG else DEFAULT_ROOT.with_name("snapshots-dev")
    return Path(os.environ.get("COC_SNAPSHOT_DIR", default)).expanduser().resolve()


def snapshot_catalog():
    catalog = os.environ.get("COC_SNAPSHOT_CATALOG", PRO_CATALOG)
    if catalog not in (PRO_CATALOG, DEV_CATALOG):
        raise ValueError("COC_SNAPSHOT_CATALOG debe ser pro_coc o dev_coc.")
    return catalog


def setting(name, default, minimum=1):
    value = int(os.environ.get(name, default))
    if value < minimum:
        raise ValueError(f"{name} debe ser como mínimo {minimum}.")
    return value


def snapshot_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}", value):
        raise ValueError("Identificador de snapshot no válido.")
    return value


def utc_timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Se esperaba una fecha UTC.")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("La fecha debe indicar la zona UTC.")
    return parsed


def read_json(path):
    with path.open(encoding="utf-8") as file:
        document = json.load(file)
    if not isinstance(document, dict):
        raise ValueError("Se esperaba un objeto JSON.")
    return document


@dataclass(frozen=True)
class LocalState:
    history: tuple[str, ...] = ()
    published_at: str | None = None
    last_sync_at: str | None = None
    sync_failed: bool = False

    @property
    def active_id(self):
        return self.history[0] if self.history else None


def read_state(root):
    try:
        data = read_json(root / STATE_FILE)
    except FileNotFoundError:
        return LocalState()

    history = data.get("history")
    if not isinstance(history, list):
        raise ValueError("Historial local no válido.")
    history = tuple(snapshot_id(value) for value in history)
    published_at = data.get("published_at")
    last_sync_at = data.get("last_sync_at")
    sync_failed = data.get("sync_failed")
    if len(set(history)) != len(history) or bool(history) != (published_at is not None):
        raise ValueError("Referencia local a snapshots incoherente.")
    if published_at is not None:
        utc_timestamp(published_at)
    if last_sync_at is not None:
        utc_timestamp(last_sync_at)
    if type(sync_failed) is not bool:
        raise ValueError("Estado local de sincronización no válido.")
    return LocalState(history, published_at, last_sync_at, sync_failed)


def write_state(root, state):
    # Temp file and pointer live on the same filesystem for atomic replacement.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=root, prefix=".state-", delete=False,
    ) as file:
        temporary = Path(file.name)
        try:
            json.dump(asdict(state), file)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            temporary.replace(root / STATE_FILE)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def snapshot_lock(root, name, *, shared=False, wait=False):
    """Keep the lock inode in place; flock releases the lock on process exit."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / name).open("a+b") as file:
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        try:
            fcntl.flock(file, mode if wait else mode | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
