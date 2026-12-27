"""Private, transactional SQLite storage for validated SyncBatch archives."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .models import ChatRecord, SyncBatch

DB_SCHEMA_VERSION = 1
DEFAULT_MAX_IMPORT_BYTES = 50 * 1024 * 1024


class ImportErrorDetail(ValueError):
    """Raised when an import file cannot be safely validated or stored."""


@dataclass(frozen=True)
class ImportResult:
    sha256: str
    run_id: str
    chats_inserted: int
    chats_updated: int
    messages_inserted: int
    messages_updated: int
    archive_created: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _utc_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


class SQLiteChatStore:
    """SQLite repository. Callers should place the DB in Termux private storage."""

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path).expanduser()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured connection and always close it after commit/rollback."""
        connection = sqlite3.connect(
            str(self.database_path), timeout=15.0, isolation_level="DEFERRED"
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chats (
                    chat_id TEXT PRIMARY KEY,
                    ad_id TEXT,
                    contact_name TEXT,
                    last_message_at TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    message_key TEXT PRIMARY KEY,
                    chat_id TEXT NOT NULL REFERENCES chats(chat_id) ON DELETE RESTRICT,
                    message_id TEXT,
                    ad_id TEXT,
                    sender_id TEXT,
                    sender_name TEXT,
                    direction TEXT,
                    text TEXT NOT NULL DEFAULT '',
                    timestamp TEXT NOT NULL,
                    attachment TEXT,
                    identity_quality TEXT NOT NULL,
                    extra_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_chat_timestamp
                    ON messages(chat_id, timestamp);
                CREATE INDEX IF NOT EXISTS idx_messages_timestamp
                    ON messages(timestamp);

                CREATE TABLE IF NOT EXISTS import_archives (
                    sha256 TEXT PRIMARY KEY,
                    source_path TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    byte_size INTEGER NOT NULL,
                    imported_at TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    schema_version INTEGER NOT NULL
                );
                """
            )
            row = db.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?)",
                    (str(DB_SCHEMA_VERSION),),
                )
            elif int(row["value"]) != DB_SCHEMA_VERSION:
                raise ImportErrorDetail(
                    f"نسخه پایگاه داده پشتیبانی نمی‌شود: {row['value']}"
                )

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def import_file(
        self, input_path: str | Path, *, max_bytes: int = DEFAULT_MAX_IMPORT_BYTES
    ) -> ImportResult:
        source = Path(input_path).expanduser()
        try:
            raw_bytes = source.read_bytes()
        except OSError as exc:
            raise ImportErrorDetail(f"خواندن فایل ورودی ناموفق بود: {exc}") from exc

        if not raw_bytes:
            raise ImportErrorDetail("فایل ورودی خالی است.")
        if len(raw_bytes) > max_bytes:
            raise ImportErrorDetail(f"حجم فایل از سقف مجاز {max_bytes} بایت بیشتر است.")

        try:
            raw_text = raw_bytes.decode("utf-8-sig")
            batch = SyncBatch.model_validate_json(raw_text)
        except (UnicodeDecodeError, ValidationError, ValueError) as exc:
            raise ImportErrorDetail(f"JSON یا قرارداد SyncBatch معتبر نیست: {exc}") from exc

        if batch.schema_version != 1:
            raise ImportErrorDetail(
                f"نسخه SyncBatch پشتیبانی نمی‌شود: {batch.schema_version}"
            )

        digest = hashlib.sha256(raw_bytes).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        source_path = str(source.resolve())
        chats = {chat.chat_id: chat for chat in batch.chats}
        # A batch may legally contain messages without an explicit chat record.
        for message in batch.messages:
            chats.setdefault(message.chat_id, ChatRecord(chat_id=message.chat_id))

        chat_inserted = chat_updated = 0
        message_inserted = message_updated = 0

        try:
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")

                for chat in chats.values():
                    exists = db.execute(
                        "SELECT 1 FROM chats WHERE chat_id = ?", (chat.chat_id,)
                    ).fetchone()
                    values = (
                        chat.ad_id,
                        chat.contact_name,
                        _utc_iso(chat.last_message_at),
                        self._json(chat.metadata),
                        now,
                        chat.chat_id,
                    )
                    if exists:
                        db.execute(
                            """UPDATE chats SET ad_id=?, contact_name=?, last_message_at=?,
                               metadata_json=?, updated_at=? WHERE chat_id=?""",
                            values,
                        )
                        chat_updated += 1
                    else:
                        db.execute(
                            """INSERT INTO chats
                               (ad_id, contact_name, last_message_at, metadata_json,
                                created_at, updated_at, chat_id)
                               VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (*values[:4], now, now, chat.chat_id),
                        )
                        chat_inserted += 1

                for message in batch.messages:
                    exists = db.execute(
                        "SELECT 1 FROM messages WHERE message_key = ?",
                        (message.message_key,),
                    ).fetchone()
                    data = message.model_dump(mode="json")
                    extra = {
                        key: value
                        for key, value in data.items()
                        if key not in {
                            "chat_id", "message_id", "message_key", "ad_id",
                            "sender_id", "sender_name", "direction", "text",
                            "timestamp", "attachment", "identity_quality",
                        }
                    }
                    values = (
                        message.chat_id, message.message_id, message.ad_id,
                        message.sender_id, message.sender_name, message.direction,
                        message.text, _utc_iso(message.timestamp), message.attachment,
                        message.identity_quality, self._json(extra), now,
                        message.message_key,
                    )
                    if exists:
                        db.execute(
                            """UPDATE messages SET chat_id=?, message_id=?, ad_id=?,
                               sender_id=?, sender_name=?, direction=?, text=?, timestamp=?,
                               attachment=?, identity_quality=?, extra_json=?, updated_at=?
                               WHERE message_key=?""",
                            values,
                        )
                        message_updated += 1
                    else:
                        db.execute(
                            """INSERT INTO messages
                               (chat_id, message_id, ad_id, sender_id, sender_name,
                                direction, text, timestamp, attachment, identity_quality,
                                extra_json, created_at, updated_at, message_key)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (*values[:-2], now, now, values[-1]),
                        )
                        message_inserted += 1

                archive = db.execute(
                    """INSERT OR IGNORE INTO import_archives
                       (sha256, source_path, raw_json, byte_size, imported_at,
                        run_id, schema_version)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        digest, source_path, raw_text, len(raw_bytes), now,
                        batch.run_id, batch.schema_version,
                    ),
                )
                archive_created = archive.rowcount == 1

            return ImportResult(
                sha256=digest,
                run_id=batch.run_id,
                chats_inserted=chat_inserted,
                chats_updated=chat_updated,
                messages_inserted=message_inserted,
                messages_updated=message_updated,
                archive_created=archive_created,
            )
        except sqlite3.Error as exc:
            raise ImportErrorDetail(f"تراکنش SQLite ناموفق بود و rollback شد: {exc}") from exc

    def counts(self) -> dict[str, int]:
        with self.connect() as db:
            return {
                table: int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                for table in ("chats", "messages", "import_archives")
            }
