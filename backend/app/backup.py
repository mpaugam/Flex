"""Daily consistent snapshot of the database in DATA_DIR/backups.

Copying flex.db while the app writes to it (a plain tar of the data folder) can capture a
half-written file. SQLite's online backup API gives a consistent copy instead, so a backup
of the data folder always holds a good database, even if it never stops the app. Photos
are plain files and need no snapshot.
"""

import logging
import sqlite3
import threading
from datetime import date
from pathlib import Path

from app.config import get_settings

log = logging.getLogger(__name__)
FIRST_DELAY = 60  # seconds after start
INTERVAL = 24 * 3600

_stop = threading.Event()


def backups_dir() -> Path:
    return get_settings().data_dir / "backups"


def snapshot(today: date | None = None) -> Path | None:
    """Write today's snapshot (replacing one made earlier today) and keep the newest
    BACKUP_KEEP. Returns its path, or None when backups are off."""
    keep = get_settings().backup_keep
    if keep <= 0:
        return None
    folder = backups_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"flex-{(today or date.today()).isoformat()}.db"
    tmp = target.with_suffix(".part")
    source = sqlite3.connect(get_settings().data_dir / "flex.db")
    try:
        dest = sqlite3.connect(tmp)
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()
    tmp.replace(target)
    for old in list_backups()[keep:]:
        old.unlink(missing_ok=True)
    return target


def list_backups() -> list[Path]:
    """Newest first."""
    folder = backups_dir()
    return sorted(folder.glob("flex-*.db"), reverse=True) if folder.is_dir() else []


def _loop() -> None:
    if _stop.wait(FIRST_DELAY):
        return
    while True:
        try:
            snapshot()
        except Exception:
            log.exception("Database snapshot failed")
        if _stop.wait(INTERVAL):
            return


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="flex-backup", daemon=True).start()


def stop() -> None:
    _stop.set()
