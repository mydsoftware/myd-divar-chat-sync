from myd_chat_sync.divar_dom import dom_snapshot_to_batch


def sample_payload():
    return {
        "conversation_id": "chat-1",
        "captured_at": "2026-12-24T08:50:23.600Z",
        "total_messages": 3,
        "messages": [
            {"index": 0, "text": "سلام", "time": "۱۱:۳۶", "sender": "peer", "cache_index": "1"},
            {"index": 1, "text": "پاسخ", "time": "۱۱:۳۷", "sender": "self", "cache_index": "2"},
            {"index": 2, "text": "سلام", "time": "۱۱:۳۶", "sender": "peer", "cache_index": "3"},
        ],
    }


def test_dom_snapshot_maps_messages_and_direction():
    batch = dom_snapshot_to_batch(sample_payload(), source="windows", run_id="run-1")
    assert batch.chats[0].chat_id == "chat-1"
    assert len(batch.messages) == 3
    assert [item.direction for item in batch.messages] == ["peer", "self", "peer"]
    assert batch.messages[0].text == "سلام"
    assert batch.messages[0].display_time == "۱۱:۳۶"
    assert batch.messages[0].timestamp_quality == "observed_at"
    assert batch.messages[0].identity_quality == "fallback_dom"


def test_dom_snapshot_keys_are_stable_across_capture_runs_and_dates():
    first = dom_snapshot_to_batch(sample_payload(), run_id="one")
    second_payload = sample_payload()
    second_payload["captured_at"] = "2027-01-03T09:10:00Z"
    second = dom_snapshot_to_batch(second_payload, run_id="two")
    assert [m.message_key for m in first.messages] == [m.message_key for m in second.messages]


def test_identical_messages_at_same_time_keep_occurrence_identity():
    batch = dom_snapshot_to_batch(sample_payload())
    assert batch.messages[0].message_key != batch.messages[2].message_key


def test_native_message_id_is_preferred():
    payload = sample_payload()
    payload["messages"] = [{
        "text": "سلام", "time": "۱۱:۳۶", "sender": "peer", "message_id": "native-1"
    }]
    batch = dom_snapshot_to_batch(payload)
    assert batch.messages[0].message_id == "native-1"
    assert batch.messages[0].identity_quality == "native"


def test_invalid_sender_is_rejected():
    payload = sample_payload()
    payload["messages"][0]["sender"] = "unknown"
    try:
        dom_snapshot_to_batch(payload)
    except ValueError as exc:
        assert "فرستنده" in str(exc)
    else:
        raise AssertionError("invalid sender must fail")
