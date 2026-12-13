"""SQLite 连接封装。"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from aisframe.store.schema import SCHEMA_SQL


class SqliteStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._conn: sqlite3.Connection | None = None
        # 两路接收机并发投喂时，所有写操作经同一把锁串行化，配合唯一约束去重。
        self._write_lock = threading.RLock()

    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.executescript(SCHEMA_SQL)
            self._migrate(self._conn)
        return self._conn

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """为旧版库补齐后加的列（CREATE TABLE IF NOT EXISTS 不会改既有表）。"""
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(ingest_jobs)")}
        if "quarantined_count" not in cols:
            conn.execute(
                "ALTER TABLE ingest_jobs ADD COLUMN quarantined_count INTEGER NOT NULL DEFAULT 0"
            )
            conn.commit()

    @contextmanager
    def write_tx(self) -> Iterator[sqlite3.Connection]:
        """串行化的写事务：并发缺口帧只能入廊一次，杜绝双升竞态。"""
        conn = self.connect()
        with self._write_lock:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
