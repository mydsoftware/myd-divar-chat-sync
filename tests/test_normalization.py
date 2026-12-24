from datetime import datetime, timezone

import pytest

from myd_chat_sync.normalization import conversation_to_batch, parse_divar_timestamp


def test_parse_divar_microseconds_timestamp():
    value = 1767225600000000
    assert parse_divar_timestamp(value) == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_conversation_maps_text_messages_and_native_ids():
    payload = {
        "conversation": {"id": "c1", "post_token": "post1", "type": "POST"},
        "messages": [{
            "id": "m1",
            "text": "سلام",
            "sent_at": "2026-01-01T00:00:00Z",
            "sender": {"side": "BUYER", "type": "USER"},
        }],
    }
    batch = conversation_to_batch(payload, source="windows", run_id="run1")
    assert batch.chats[0].chat_id == "c1"
    assert batch.messages[0].message_id == "m1"
    assert batch.messages[0].direction == "BUYER"
    assert batch.messages[0].identity_quality == "native"


def test_conversation_without_id_is_rejected():
    with pytest.raises(ValueError):
        conversation_to_batch({"conversation": {}, "messages": []}, source="android")


def test_messages_without_timestamp_are_skipped():
    payload = {
        "conversation": {"id": "c1"},
        "messages": [{"id": "m1", "text": "x"}],
    }
    assert conversation_to_batch(payload, source="windows").messages == []
