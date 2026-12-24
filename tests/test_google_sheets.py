from myd_chat_sync.google_sheets import (
    column_letter,
    quote_sheet_title,
    row_from_mapping,
)


def test_column_letter_supports_multi_letter_columns():
    assert column_letter(1) == "A"
    assert column_letter(26) == "Z"
    assert column_letter(27) == "AA"
    assert column_letter(702) == "ZZ"


def test_column_letter_rejects_non_positive_values():
    try:
        column_letter(0)
    except ValueError as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


def test_quote_sheet_title_escapes_apostrophes():
    assert quote_sheet_title("User's Messages") == "'User''s Messages'"


def test_row_from_mapping_uses_header_order_and_empty_defaults():
    assert row_from_mapping(
        ["message_key", "chat_id", "text"],
        {"text": "سلام", "message_key": "k1"},
    ) == ["k1", "", "سلام"]
