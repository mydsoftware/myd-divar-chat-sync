from datetime import datetime, timezone

from myd_chat_sync.models import MessageRecord, SyncBatch
from myd_chat_sync.queue import SQLiteMessageQueue


def message(key="m-1"):
    return MessageRecord(
        chat_id="chat-1", message_key=key, text="سلام",
        timestamp=datetime(2026, 12, 24, tzinfo=timezone.utc),
    )


def test_enqueue_is_idempotent_and_persists(tmp_path):
    db = tmp_path / "queue.sqlite3"
    with SQLiteMessageQueue(db) as queue:
        batch = SyncBatch(source="windows", run_id="run-1", messages=[message()])
        assert queue.enqueue(batch) == 1
        assert queue.enqueue(batch) == 0
        assert queue.counts() == {"pending": 1, "synced": 0, "failed": 0}
    with SQLiteMessageQueue(db) as reopened:
        assert reopened.get("m-1")["status"] == "pending"
        assert reopened.claim_pending()[0].message.text == "سلام"


def test_claim_lease_and_mark_synced():
    with SQLiteMessageQueue(":memory:") as queue:
        queue.enqueue([message()])
        claimed = queue.claim_pending(now=100)
        assert len(claimed) == 1
        assert queue.claim_pending(now=101) == []
        assert queue.mark_synced("m-1", "wrong-token", now=102) is False
        assert queue.mark_synced("m-1", claimed[0].lease_token, now=102)
        assert queue.counts()["synced"] == 1


def test_expired_lease_is_recoverable():
    with SQLiteMessageQueue(":memory:") as queue:
        queue.enqueue([message()])
        first = queue.claim_pending(now=100, lease_seconds=10)[0]
        second = queue.claim_pending(now=111, lease_seconds=10)[0]
        assert first.lease_token != second.lease_token
        assert queue.mark_synced("m-1", first.lease_token) is False
        assert queue.mark_synced("m-1", second.lease_token, now=112) is True


def test_retry_backoff_then_terminal_failure():
    with SQLiteMessageQueue(":memory:") as queue:
        queue.enqueue([message()])
        first = queue.claim_pending(now=100)[0]
        assert queue.mark_failed(
            "m-1", first.lease_token, "network", max_attempts=2,
            base_delay_seconds=5, now=100,
        ) == "pending"
        assert queue.claim_pending(now=104) == []
        second = queue.claim_pending(now=105)[0]
        assert queue.mark_failed(
            "m-1", second.lease_token, "still offline", max_attempts=2, now=105
        ) == "failed"
        assert queue.counts()["failed"] == 1
        assert queue.retry_failed("m-1", now=200)
        assert queue.counts()["pending"] == 1


def test_stale_lease_cannot_mutate_row():
    with SQLiteMessageQueue(":memory:") as queue:
        queue.enqueue([message()])
        old = queue.claim_pending(now=1, lease_seconds=1)[0]
        new = queue.claim_pending(now=3, lease_seconds=10)[0]
        assert queue.mark_failed("m-1", old.lease_token, "late") is None
        assert queue.mark_synced("m-1", new.lease_token, now=4)

def test_two_connections_cannot_claim_same_message(tmp_path):
    db = tmp_path / "shared.sqlite3"
    first_queue = SQLiteMessageQueue(db)
    second_queue = SQLiteMessageQueue(db)
    try:
        first_queue.enqueue([message()])
        first_claim = first_queue.claim_pending(now=10)
        second_claim = second_queue.claim_pending(now=10)
        assert len(first_claim) == 1
        assert second_claim == []
        assert first_queue.mark_synced("m-1", first_claim[0].lease_token, now=11)
    finally:
        first_queue.close()
        second_queue.close()


def test_expired_lease_is_rejected_even_before_reclaim():
    with SQLiteMessageQueue(":memory:") as queue:
        queue.enqueue([message()])
        claimed = queue.claim_pending(now=100, lease_seconds=5)[0]
        assert queue.mark_synced("m-1", claimed.lease_token, now=106) is False
        assert queue.mark_failed("m-1", claimed.lease_token, "late", now=106) is None
