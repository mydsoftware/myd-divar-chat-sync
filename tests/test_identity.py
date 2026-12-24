from datetime import datetime, timezone

from myd_chat_sync.identity import make_message_key


def test_native_id_is_stable():
    a = make_message_key("c1", "m1")
    b = make_message_key("c1", "m1")
    assert a == b
    assert a[1] == "native"


def test_native_id_scoped_to_chat():
    assert make_message_key("c1", "m1")[0] != make_message_key("c2", "m1")[0]


def test_fallback_is_deterministic():
    ts = datetime(2026, 1, 1, tzinfo=timezone.utc)
    a = make_message_key("c1", None, sender_id="u1", text="hello  world", timestamp=ts)
    b = make_message_key("c1", None, sender_id="u1", text="hello world", timestamp=ts)
    assert a == b
    assert a[1] == "fallback"
