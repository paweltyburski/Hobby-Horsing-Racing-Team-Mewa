"""Proste odświeżanie w tle: co minutę sprawdza, które źródła są „przeterminowane" (refresh_every)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime

from . import db
from .adapters import all_adapters
from .config import Settings
from .pipeline.run import run_source, sync_manual_venues
from .timeutil import now_utc

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, settings: Settings, interval_s: float = 60.0) -> None:
        self._settings = settings
        self._interval = interval_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="scheduler", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _due(self, conn, name: str, refresh_every) -> bool:
        last = db.last_run(conn, name)
        if last is None:
            return True
        if last["status"] == "running":
            return False
        return now_utc() - datetime.fromisoformat(last["started_at"]) >= refresh_every

    def _loop(self) -> None:
        conn = db.connect(self._settings.db_path)
        sync_manual_venues(conn)
        while not self._stop.is_set():
            for name, adapter in all_adapters().items():
                if self._stop.is_set():
                    break
                try:
                    if self._due(conn, name, adapter.refresh_every):
                        run_source(adapter, conn, self._settings)
                except Exception:  # noqa: BLE001
                    log.exception("Scheduler: błąd przy źródle %s", name)
            self._stop.wait(self._interval)
        conn.close()
