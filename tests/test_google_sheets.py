from datetime import datetime, timezone

from myd_chat_sync.google_sheets import (
    SHEETS,
    GoogleSheetsClient,
    column_letter,
    quote_sheet_title,
    row_from_mapping,
)
from myd_chat_sync.models import ChatRecord, MessageRecord, SyncBatch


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


class FakeRequest:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class FakeValues:
    def __init__(self, sheets):
        self.sheets = sheets
        self.writes = []

    def get(self, spreadsheetId, range):
        title = range.split("!")[0].strip("'").replace("''", "'")
        if range.endswith("!1:1"):
            return FakeRequest({"values": [self.sheets[title][0]]})
        return FakeRequest({"values": self.sheets[title]})

    def batchUpdate(self, spreadsheetId, body):
        self.writes.append(body)
        return FakeRequest({"totalUpdatedRows": sum(len(x["values"]) for x in body["data"])})


class FakeSpreadsheets:
    def __init__(self, sheets):
        self.data = sheets
        self.values_api = FakeValues(sheets)

    def get(self, spreadsheetId, fields=None):
        metadata = {
            "spreadsheetId": spreadsheetId,
            "properties": {"title": "MYD Test Sheet"},
            "sheets": [
                {"properties": {"sheetId": i, "title": name}}
                for i, name in enumerate(self.data)
            ],
        }
        return FakeRequest(metadata)

    def values(self):
        return self.values_api

    def batchUpdate(self, spreadsheetId, body):
        return FakeRequest({"replies": []})


class FakeService:
    def __init__(self, sheets):
        self.api = FakeSpreadsheets(sheets)

    def spreadsheets(self):
        return self.api


def test_check_access_reads_spreadsheet_metadata():
    fake = FakeService({
        name: [list(headers)]
        for name, headers in SHEETS.items()
    })
    client = GoogleSheetsClient(
        spreadsheet_id="sheet-id",
        service=fake,
    )

    result = client.check_access()

    assert result["ok"] is True
    assert result["spreadsheet_name"] == "MYD Test Sheet"
    assert "Messages" in result["sheets"]


def test_push_deduplicates_by_named_header_and_writes_new_message():
    message_headers = list(SHEETS["Messages"])
    message_headers[0], message_headers[1] = message_headers[1], message_headers[0]
    existing_message = row_from_mapping(
        message_headers,
        {
            "message_key": "already-there",
            "chat_id": "old-chat",
            "timestamp": "2026-12-24T10:00:00Z",
            "text": "old",
        },
    )
    sheet_data = {
        "Chats": [list(SHEETS["Chats"])],
        "Messages": [message_headers, existing_message],
        "Ads": [list(SHEETS["Ads"])],
        "Contacts": [list(SHEETS["Contacts"])],
        "SyncLog": [list(SHEETS["SyncLog"])],
    }
    fake = FakeService(sheet_data)
    client = GoogleSheetsClient(spreadsheet_id="sheet-id", service=fake)

    batch = SyncBatch(
        source="windows",
        run_id="run-test",
        chats=[ChatRecord(chat_id="chat-new", contact_name="test")],
        messages=[
            MessageRecord(
                chat_id="old-chat",
                message_key="already-there",
                timestamp=datetime(2026, 12, 24, tzinfo=timezone.utc),
                text="old",
            ),
            MessageRecord(
                chat_id="chat-new",
                message_key="new-key",
                timestamp=datetime(2026, 12, 24, 1, tzinfo=timezone.utc),
                text="new",
            ),
        ],
    )

    result = client.push(batch)

    assert result["messages_received"] == 2
    assert result["messages_inserted"] == 1
    assert result["messages_skipped"] == 1

    writes = fake.api.values_api.writes
    assert len(writes) == 1
    message_write = next(
        item for item in writes[0]["data"]
        if item["range"].startswith("'Messages'!")
    )
    assert message_write["values"][0][message_headers.index("message_key")] == "new-key"
