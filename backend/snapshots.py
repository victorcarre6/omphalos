from __future__ import annotations

import json
import logging
import sqlite3
import time
from concurrent.futures import Future
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event, Lock, Thread


@dataclass(frozen=True)
class Snapshot:
    data: object = None
    generated_at: float | None = None
    checked_at: float | None = None
    error: str | None = None


class SnapshotStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    source TEXT PRIMARY KEY,
                    payload TEXT,
                    generated_at REAL,
                    checked_at REAL NOT NULL,
                    error TEXT
                )
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=1)

    def load(self, source):
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT payload, generated_at, checked_at, error FROM snapshots WHERE source = ?",
                (source,),
            ).fetchone()
        if row is None:
            return Snapshot()
        payload, generated_at, checked_at, error = row
        data = json.loads(payload) if payload is not None else None
        return Snapshot(data, generated_at, checked_at, error)

    def save(self, source, snapshot):
        payload = json.dumps(snapshot.data, allow_nan=False) if snapshot.data is not None else None
        with closing(self.connect()) as db, db:
            db.execute("""
                INSERT INTO snapshots (source, payload, generated_at, checked_at, error)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source) DO UPDATE SET
                    payload = COALESCE(excluded.payload, snapshots.payload),
                    generated_at = COALESCE(excluded.generated_at, snapshots.generated_at),
                    checked_at = excluded.checked_at,
                    error = excluded.error
            """, (source, payload, snapshot.generated_at, snapshot.checked_at, snapshot.error))


class SnapshotSource:
    def __init__(self, store, name, collect, interval, budget):
        self.store = store
        self.name = name
        self.collect = collect
        self.interval = interval
        self.budget = budget
        self._snapshot = store.load(name)
        self._lock = Lock()
        self._wake = Event()
        self._active = False
        self._stopped = False

    def start(self):
        Thread(target=self._run, name=f"poll-{self.name}", daemon=True).start()

    def stop(self):
        with self._lock:
            self._stopped = True
            self._wake.set()

    def request(self):
        """Programme une collecte et renvoie la génération visible au moment de la demande."""

        with self._lock:
            if not self._active:
                self._wake.set()
            return self._snapshot.generated_at

    def read(self):
        with self._lock:
            snapshot = self._snapshot

        generated = snapshot.generated_at
        if generated is None:
            freshness = "unavailable"
        elif snapshot.error is not None or time.time() - generated > self.interval + self.budget:
            freshness = "stale"
        else:
            freshness = "fresh"
        return {
            "data": snapshot.data,
            "generated_at": generated,
            "checked_at": snapshot.checked_at,
            "freshness": freshness,
            "error": snapshot.error,
        }

    def _publish(self, attempt, worker_done):
        # transaction hors du verrou de lecture
        try:
            self.store.save(self.name, attempt)
        except (sqlite3.Error, ValueError, TypeError) as exc:
            error = f"Snapshot write failed: {exc}"
            attempt = Snapshot(checked_at=attempt.checked_at, error=error)

        # publication
        with self._lock:
            self._snapshot = attempt if attempt.error is None else replace(
                self._snapshot, checked_at=attempt.checked_at, error=attempt.error
            )
            self._active = not worker_done
        if attempt.error is not None:
            log_content = f"{self.name}: {attempt.error}"
            logging.getLogger(__name__).warning(log_content)

    def _run(self):
        delay = 0
        while True:
            self._wake.wait(delay)
            with self._lock:
                if self._stopped:
                    return
                self._wake.clear()
                self._active = True
            started = time.monotonic()
            done = Event()
            result = Future()

            def collect():
                try:
                    result.set_result(self.collect())
                except Exception as exc:
                    result.set_exception(exc)
                finally:
                    done.set()

            Thread(target=collect, name=f"collect-{self.name}", daemon=True).start()
            worker_done = done.wait(self.budget)
            checked_at = time.time()
            if worker_done:
                try:
                    data = result.result()
                except Exception as exc:
                    error = str(exc) or type(exc).__name__
                    attempt = Snapshot(checked_at=checked_at, error=error)
                else:
                    attempt = Snapshot(data, checked_at, checked_at)
            else:
                error = f"Collection exceeded {self.budget:g} s"
                attempt = Snapshot(checked_at=checked_at, error=error)
            self._publish(attempt, worker_done)
            if not worker_done:
                # un appel bloqué reste seul jusqu'à son retour
                done.wait()
                with self._lock:
                    self._active = False
            delay = max(0, self.interval - (time.monotonic() - started))
