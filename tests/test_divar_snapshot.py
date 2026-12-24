from myd_chat_sync.divar_snapshot import extract_conversations


def test_extracts_uuid_and_short_conversation_ids():
    snapshot = {
        "controls": [
            {"tag": "a", "href": "https://divar.ir/chat"},
            {"tag": "a", "href": "/chat/postchi", "text": "پستچی"},
            {"tag": "a", "href": "/chat/a915ba4e-ebb8-4f36-9d03-9f35a9906457", "text": "چت اول"},
            {"tag": "a", "href": "/chat/waI42N2O", "text": "چت دوم"},
        ]
    }
    result = extract_conversations(snapshot)
    assert [item["conversation_id"] for item in result] == [
        "a915ba4e-ebb8-4f36-9d03-9f35a9906457",
        "waI42N2O",
    ]


def test_deduplicates_and_preserves_first_occurrence():
    snapshot = {
        "controls": [
            {"href": "/chat/abc123", "text": "اول"},
            {"href": "https://divar.ir/chat/abc123?x=1", "text": "دوم"},
        ]
    }
    result = extract_conversations(snapshot)
    assert len(result) == 1
    assert result[0]["preview"] == "اول"


def test_ignores_non_chat_and_nested_paths():
    snapshot = {
        "controls": [
            {"href": "/help"},
            {"href": "/chat/"},
            {"href": "/chat/postchi"},
            {"href": "/chat/id/extra"},
        ]
    }
    assert extract_conversations(snapshot) == []


def test_rejects_invalid_controls_shape():
    import pytest

    with pytest.raises(ValueError, match="controls"):
        extract_conversations({"controls": {}})
