"""Durable, platform-neutral SQLite outbox for chat messages.

The queue is a local delivery mechanism, not a cross-device lock. A single
coordinator/writer is still required when multiple devices target one Sheet.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .models import MessageRecord, SyncBatch

_SCHEMA_VERSION = 1


def _utc_now() -> float:
    return datetime.now(timezone.utc).timestamp()


@dataclass(frozen=True)
class QueuedMessage:
    message: MessageRecord
    attempt_count: int
    lease_token: str


class SQLiteMessageQueue:
    """SQLite-backed transactional outbox with leases and exponential retry.

    States are pending, synced and failed. A claimed item remains pending and
    carries a lease; an expired lease becomes claimable without a repair job.
    """

    def __init__(self, database: str | Path, *, busy_timeout_ms: int = 5000):
        self.database = (
            ":memory:" if str(database) == ":memory:"
            else str(Path(database).expanduser())
        )
        if self.database != ":memory:":
            Path(self.database).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.database, timeout=busy_timeout_ms / 1000,
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
        if self.database != ":memory:":
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA synchronous=FULL")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock, self._connection:
            version = self._connection.execute("PRAGMA user_version").fetchone()[0]
            if version > _SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema {version} is newer than supported "
                    f"schema {_SCHEMA_VERSION}"
                )
            if version == 0:
                self._connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS message_queue (
                        message_key TEXT PRIMARY KEY NOT NULL,
                        chat_id TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending'
                            CHECK(status IN ('pending', 'synced', 'failed')),
                        attempt_count INTEGER NOT NULL DEFAULT 0
                            CHECK(attempt_count >= 0),
                        next_attempt_at REAL NOT NULL DEFAULT 0,
                        lease_token TEXT,
                        lease_until REAL,
                        last_error TEXT,
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL,
                        synced_at REAL
                    );
                    CREATE INDEX IF NOT EXISTS idx_queue_due
                        ON message_queue(status, next_attempt_at, lease_until);
                    CREATE INDEX IF NOT EXISTS idx_queue_chat
                        ON message_queue(chat_id);
                    PRAGMA user_version=1;
                    """
                )

    def enqueue(self, batch: SyncBatch | Iterable[MessageRecord]) -> int:
        """Insert messages idempotently; returns the number of new rows."""
        messages = batch.messages if isinstance(batch, SyncBatch) else list(batch)
        now = _utc_now()
        rows = [
            (
                item.message_key, item.chat_id,
                json.dumps(item.model_dump(mode="json"), ensure_ascii=False),
                now, now,
            )
            for item in messages
        ]
        if not rows:
            return 0
        with self._lock, self._connection:
            before = self._connection.total_changes
            self._connection.executemany(
                """
                INSERT OR IGNORE INTO message_queue
                    (message_key, chat_id, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )
            return self._connection.total_changes - before

    def claim_pending(
        self, *, limit: int = 100, lease_seconds: int = 120, now: float | None = None
    ) -> list[QueuedMessage]:
        """Lease due pending rows atomically for one writer process."""
        if limit < 1 or lease_seconds < 1:
            raise ValueError("limit and lease_seconds must be positive")
        instant = _utc_now() if now is None else float(now)
        token = uuid.uuid4().hex
        # BEGIN IMMEDIATE serializes competing claimers across separate
        # SQLite connections/processes before they select eligible rows.
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                rows = self._connection.execute(
                    """
                    SELECT message_key, payload_json, attempt_count
                    FROM message_queue
                    WHERE status='pending'
                      AND next_attempt_at <= ?
                      AND (lease_until IS NULL OR lease_until <= ?)
                    ORDER BY created_at, message_key
                    LIMIT ?
                    """,
                    (instant, instant, limit),
                ).fetchall()
                if rows:
                    keys = [row["message_key"] for row in rows]
                    placeholders = ",".join("?" for _ in keys)
                    self._connection.execute(
                        f"""
                        UPDATE message_queue
                        SET lease_token=?, lease_until=?, updated_at=?
                        WHERE status='pending' AND message_key IN ({placeholders})
                        """,
                        (token, instant + lease_seconds, instant, *keys),
                    )
                self._connection.commit()
            except Exception:
                self._connection.rollback()
                raise
            if not rows:
                return []
        return [
            QueuedMessage(
                message=MessageRecord.model_validate(json.loads(row["payload_json"])),
                attempt_count=row["attempt_count"],
                lease_token=token,
            )
            for row in rows
        ]

    def mark_synced(
        self, message_key: str, lease_token: str, *, now: float | None = None
    ) -> bool:
        instant = _utc_now() if now is None else float(now)
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                UPDATE message_queue
                SET status='synced', synced_at=?, updated_at=?,
                    lease_token=NULL, lease_until=NULL, last_error=NULL
                WHERE message_key=? AND status='pending' AND lease_token=?
                  AND lease_until > ?
                """,
                (instant, instant, message_key, lease_token, instant),
            )
            return cursor.rowcount == 1

    def mark_failed(
        self,
        message_key: str,
        lease_token: str,
        error: str,
        *,
        max_attempts: int = 8,
        base_delay_seconds: float = 2.0,
        max_delay_seconds: float = 3600.0,
        now: float | None = None,
    ) -> str | None:
        """Record a failed attempt and schedule retry or terminal failure.

        Returns the resulting state, or None when the lease is stale/unknown.
        """
        if max_attempts < 1 or base_delay_seconds < 0 or max_delay_seconds < 0:
            raise ValueError("Invalid retry policy")
        instant = _utc_now() if now is None else float(now)
        with self._lock, self._connection:
            row = self._connection.execute(
                """
                SELECT attempt_count FROM message_queue
                WHERE message_key=? AND status='pending' AND lease_token=?
                  AND lease_until > ?
                """,
                (message_key, lease_token, instant),
            ).fetchone()
            if row is None:
                return None
            attempts = row["attempt_count"] + 1
            state = "failed" if attempts >= max_attempts else "pending"
            delay = min(base_delay_seconds * (2 ** min(attempts - 1, 30)), max_delay_seconds)
            self._connection.execute(
                """
                UPDATE message_queue
                SET status=?, attempt_count=?, next_attempt_at=?,
                    lease_token=NULL, lease_until=NULL, last_error=?, updated_at=?
                WHERE message_key=?
                """,
                (
                    state, attempts, instant + delay if state == "pending" else instant,
                    str(error)[:2000], instant, message_key,
                ),
            )
            return state

    def retry_failed(self, message_key: str, *, now: float | None = None) -> bool:
        """Manually return a terminally failed row to the pending queue."""
        instant = _utc_now() if now is None else float(now)
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                UPDATE message_queue
                SET status='pending', next_attempt_at=?, lease_token=NULL,
                    lease_until=NULL, last_error=NULL, updated_at=?
                WHERE message_key=? AND status='failed'
                """,
                (instant, instant, message_key),
            )
            return cursor.rowcount == 1

    def counts(self) -> dict[str, int]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT status, COUNT(*) AS amount FROM message_queue GROUP BY status"
            ).fetchall()
        result = {"pending": 0, "synced": 0, "failed": 0}
        result.update({row["status"]: row["amount"] for row in rows})
        return result

    def get(self, message_key: str) -> dict | None:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT message_key, chat_id, status, attempt_count,
                       next_attempt_at, lease_until, last_error, created_at,
                       updated_at, synced_at
                FROM message_queue WHERE message_key=?
                """,
                (message_key,),
            ).fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> "SQLiteMessageQueue":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
