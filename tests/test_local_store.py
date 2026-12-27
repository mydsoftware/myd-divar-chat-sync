import json

import pytest

from myd_chat_sync.local_store import ImportErrorDetail, SQLiteChatStore


def make_batch():
    return {
        "schema_version": 1,
        "source": "synthetic-test-fixture",
        "run_id": "test-run-001",
        "chats": [{"chat_id": "chat-test-01", "ad_id": "ad-test-01",
                   "contact_name": "مخاطب آزمایشی", "metadata": {"fixture": True}}],
        "messages": [{
            "chat_id": "chat-test-01", "message_id": "message-test-01",
            "message_key": "stable-test-key-01", "text": "سلام؛ متن آزمایشی فارسی",
            "timestamp": "2026-12-27T10:00:00Z", "direction": "incoming",
            "identity_quality": "native", "display_time": "۱۳:۳۰", "source_index": 0,
        }],
        "started_at": "2026-12-27T10:01:00Z",
    }


def write_batch(path, payload=None):
    path.write_text(json.dumps(payload if payload is not None else make_batch(),
                               ensure_ascii=False), encoding="utf-8")
    return path


def test_import_and_reimport_are_idempotent(tmp_path):
    store = SQLiteChatStore(tmp_path / "private" / "archive.db")
    source = write_batch(tmp_path / "batch.json")
    first = store.import_file(source)
    second = store.import_file(source)
    assert first.chats_inserted == first.messages_inserted == 1
    assert first.archive_created is True
    assert second.chats_updated == second.messages_updated == 1
    assert second.archive_created is False
    assert store.counts() == {"chats": 1, "messages": 1, "import_archives": 1}
    with store.connect() as db:
        message = db.execute("SELECT text, extra_json FROM messages").fetchone()
        archive = db.execute("SELECT raw_json FROM import_archives").fetchone()
    assert message["text"] == "سلام؛ متن آزمایشی فارسی"
    assert json.loads(message["extra_json"])["display_time"] == "۱۳:۳۰"
    assert "synthetic-test-fixture" in archive["raw_json"]


def test_message_without_chat_record_creates_placeholder_chat(tmp_path):
    payload = make_batch()
    payload["chats"] = []
    store = SQLiteChatStore(tmp_path / "archive.db")
    result = store.import_file(write_batch(tmp_path / "batch.json", payload))
    assert result.chats_inserted == 1
    assert store.counts()["messages"] == 1


def test_invalid_json_does_not_change_database(tmp_path):
    source = tmp_path / "invalid.json"
    source.write_text("{broken", encoding="utf-8")
    store = SQLiteChatStore(tmp_path / "archive.db")
    with pytest.raises(ImportErrorDetail):
        store.import_file(source)
    assert store.counts() == {"chats": 0, "messages": 0, "import_archives": 0}


def test_invalid_batch_contract_is_rejected(tmp_path):
    payload = make_batch()
    payload["messages"][0]["timestamp"] = "not-a-timestamp"
    store = SQLiteChatStore(tmp_path / "archive.db")
    with pytest.raises(ImportErrorDetail):
        store.import_file(write_batch(tmp_path / "invalid.json", payload))
    assert store.counts()["chats"] == 0


def test_database_failure_rolls_back_everything(tmp_path):
    store = SQLiteChatStore(tmp_path / "archive.db")
    with store.connect() as db:
        db.execute("""CREATE TRIGGER reject_message BEFORE INSERT ON messages
                      BEGIN SELECT RAISE(ABORT, 'forced test failure'); END""")
    source = write_batch(tmp_path / "batch.json")
    with pytest.raises(ImportErrorDetail, match="rollback"):
        store.import_file(source)
    assert store.counts() == {"chats": 0, "messages": 0, "import_archives": 0}


def test_input_size_limit_is_enforced(tmp_path):
    store = SQLiteChatStore(tmp_path / "archive.db")
    source = write_batch(tmp_path / "batch.json")
    with pytest.raises(ImportErrorDetail, match="حجم"):
        store.import_file(source, max_bytes=8)


def test_same_message_key_updates_existing_record(tmp_path):
    store = SQLiteChatStore(tmp_path / "archive.db")
    store.import_file(write_batch(tmp_path / "first.json"))
    payload = make_batch()
    payload["run_id"] = "test-run-002"
    payload["messages"][0]["text"] = "متن اصلاح‌شده"
    result = store.import_file(write_batch(tmp_path / "second.json", payload))
    assert result.messages_inserted == 0
    assert result.messages_updated == 1
    with store.connect() as db:
        row = db.execute("SELECT text FROM messages").fetchone()
    assert row["text"] == "متن اصلاح‌شده"
    assert store.counts()["messages"] == 1
