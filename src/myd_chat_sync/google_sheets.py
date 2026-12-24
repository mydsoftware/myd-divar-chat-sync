"""Direct Google Sheets API client using per-device OAuth 2.0 credentials."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

SHEETS = {
    "Chats": [
        "chat_id", "ad_id", "contact_name", "last_message_at",
        "metadata_json", "updated_at",
    ],
    "Messages": [
        "message_key", "chat_id", "message_id", "ad_id", "sender_id",
        "sender_name", "direction", "text", "timestamp", "attachment",
        "identity_quality", "first_seen_at", "display_time",
        "timestamp_quality",
    ],
    "Ads": ["ad_id", "chat_id", "metadata_json", "updated_at"],
    "Contacts": [
        "contact_key", "chat_id", "contact_name", "metadata_json", "updated_at",
    ],
    "SyncLog": [
        "run_id", "source", "started_at", "finished_at", "chats_received",
        "messages_received", "messages_inserted", "status",
    ],
}

_WRITE_LOCK = threading.Lock()


class GoogleSheetsError(RuntimeError):
    """Raised when direct Google Sheets API access fails."""


def column_letter(number: int) -> str:
    """Convert a 1-based column number to an A1 column label."""
    if number < 1:
        raise ValueError("Column number must be positive")
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def quote_sheet_title(title: str) -> str:
    """Quote a sheet title for A1 notation."""
    return "'" + title.replace("'", "''") + "'"


def row_from_mapping(headers: list[str], values: dict[str, Any]) -> list[Any]:
    """Build a row in the exact order of the sheet headers."""
    return [values.get(header, "") for header in headers]


class GoogleSheetsClient:
    """OAuth-authenticated client for a single Google Spreadsheet.

    A single writer should be used at a time. Google Sheets does not provide a
    unique constraint on message_key, so concurrent writers on different
    devices can race between the deduplication read and the write.
    """

    def __init__(
        self,
        spreadsheet_id: str | None = None,
        credentials_file: str | None = None,
        token_file: str | None = None,
        service: Any | None = None,
    ) -> None:
        self.spreadsheet_id = (
            spreadsheet_id or os.getenv("MYD_GOOGLE_SPREADSHEET_ID", "")
        ).strip()
        self.credentials_file = Path(
            credentials_file
            or os.getenv("MYD_GOOGLE_CLIENT_SECRETS", "credentials.json")
        )
        self.token_file = Path(
            token_file or os.getenv("MYD_GOOGLE_TOKEN", "token.json")
        )
        if not self.spreadsheet_id:
            raise GoogleSheetsError(
                "MYD_GOOGLE_SPREADSHEET_ID تنظیم نشده است."
            )
        self.service = service or self._build_service()

    def _build_service(self) -> Any:
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise GoogleSheetsError(
                "کتابخانه‌های Google API نصب نیستند؛ "
                "دستور pip install -e . را اجرا کنید."
            ) from exc

        credentials = None
        if self.token_file.exists():
            try:
                credentials = Credentials.from_authorized_user_file(
                    str(self.token_file), SCOPES
                )
            except (ValueError, OSError):
                credentials = None

        if credentials and credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except Exception as exc:
                raise GoogleSheetsError(
                    "تمدید OAuth ناموفق بود؛ دوباره sheets-auth را اجرا کنید."
                ) from exc

        if not credentials or not credentials.valid:
            if not self.credentials_file.is_file():
                raise GoogleSheetsError(
                    f"فایل OAuth پیدا نشد: {self.credentials_file}. "
                    "فایل Desktop OAuth را از Google Cloud دریافت کنید."
                )

            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.credentials_file), SCOPES
            )
            default_browser = "1" if os.name == "nt" else "0"
            open_browser = os.getenv(
                "MYD_GOOGLE_OPEN_BROWSER", default_browser
            ).strip().lower() in {"1", "true", "yes", "on"}

            try:
                credentials = flow.run_local_server(
                    host="127.0.0.1",
                    port=0,
                    open_browser=open_browser,
                    authorization_prompt_message=(
                        "لینک ورود Google را در مرورگر باز کنید: {url}"
                    ),
                    success_message=(
                        "مجوز Google دریافت شد. می‌توانید این پنجره را ببندید."
                    ),
                    access_type="offline",
                    prompt="consent",
                )
            except Exception as exc:
                raise GoogleSheetsError(
                    f"فرآیند OAuth کامل نشد: {exc}"
                ) from exc

        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(credentials.to_json(), encoding="utf-8")
        try:
            self.token_file.chmod(0o600)
        except OSError:
            pass

        try:
            return build(
                "sheets",
                "v4",
                credentials=credentials,
                cache_discovery=False,
            )
        except Exception as exc:
            raise GoogleSheetsError(
                f"ساخت Google Sheets API client ناموفق بود: {exc}"
            ) from exc

    def check_access(self) -> dict[str, Any]:
        """Read spreadsheet metadata; does not modify any cell."""
        try:
            result = (
                self.service.spreadsheets()
                .get(
                    spreadsheetId=self.spreadsheet_id,
                    fields="spreadsheetId,properties.title,sheets.properties.title",
                )
                .execute()
            )
        except Exception as exc:
            raise GoogleSheetsError(
                f"دسترسی به Spreadsheet ناموفق بود: {exc}"
            ) from exc

        return {
            "ok": True,
            "spreadsheet_id": result.get("spreadsheetId", self.spreadsheet_id),
            "spreadsheet_name": result.get("properties", {}).get("title", ""),
            "sheets": [
                item.get("properties", {}).get("title", "")
                for item in result.get("sheets", [])
            ],
        }

    def _ensure_sheets(self) -> dict[str, list[str]]:
        metadata = (
            self.service.spreadsheets()
            .get(
                spreadsheetId=self.spreadsheet_id,
                fields="sheets.properties(sheetId,title)",
            )
            .execute()
        )
        existing = {
            item["properties"]["title"]: item["properties"]["sheetId"]
            for item in metadata.get("sheets", [])
        }

        missing = [name for name in SHEETS if name not in existing]
        if missing:
            requests = [
                {"addSheet": {"properties": {"title": name}}}
                for name in missing
            ]
            self.service.spreadsheets().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"requests": requests},
            ).execute()

        headers_by_sheet: dict[str, list[str]] = {}
        header_updates = []

        for name, required in SHEETS.items():
            current_result = (
                self.service.spreadsheets()
                .values()
                .get(
                    spreadsheetId=self.spreadsheet_id,
                    range=f"{quote_sheet_title(name)}!1:1",
                )
                .execute()
            )
            current_rows = current_result.get("values", [])
            current = [str(value).strip() for value in current_rows[0]] if current_rows else []

            if not current:
                current = list(required)
                header_updates.append({
                    "range": f"{quote_sheet_title(name)}!A1:{column_letter(len(current))}1",
                    "values": [current],
                })
            else:
                for header in required:
                    if header not in current:
                        current.append(header)
                        col = column_letter(len(current))
                        header_updates.append({
                            "range": f"{quote_sheet_title(name)}!{col}1",
                            "values": [[header]],
                        })

            headers_by_sheet[name] = current

        if header_updates:
            self.service.spreadsheets().values().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"valueInputOption": "RAW", "data": header_updates},
            ).execute()

        return headers_by_sheet

    def _read_sheet(self, name: str) -> list[list[Any]]:
        result = (
            self.service.spreadsheets()
            .values()
            .get(
                spreadsheetId=self.spreadsheet_id,
                range=f"{quote_sheet_title(name)}!A:ZZ",
            )
            .execute()
        )
        return result.get("values", [])

    def push(self, batch: Any) -> dict[str, Any]:
        """Append new messages and upsert chats with one values batch request."""
        payload = batch.model_dump(mode="json")
        messages = payload.get("messages", [])
        chats = payload.get("chats", [])

        for index, message in enumerate(messages):
            if not message.get("message_key") or not message.get("chat_id") or not message.get("timestamp"):
                raise GoogleSheetsError(
                    f"پیام شماره {index} فاقد message_key، chat_id یا timestamp است."
                )

        # Protect concurrent calls within this Python process. Cross-device
        # concurrency is intentionally documented as single-writer only.
        with _WRITE_LOCK:
            try:
                headers = self._ensure_sheets()
                message_headers = headers["Messages"]
                message_map = {name: i for i, name in enumerate(message_headers)}
                if "message_key" not in message_map:
                    raise GoogleSheetsError("ستون message_key در Messages وجود ندارد.")

                message_data = self._read_sheet("Messages")
                existing_keys = set()
                key_index = message_map["message_key"]
                for row in message_data[1:]:
                    if len(row) > key_index and row[key_index]:
                        existing_keys.add(str(row[key_index]))

                now = datetime.now(timezone.utc).isoformat()
                new_message_rows = []

                for message in messages:
                    key = str(message["message_key"])
                    if key in existing_keys:
                        continue
                    existing_keys.add(key)

                    values = {
                        "message_key": key,
                        "chat_id": message["chat_id"],
                        "message_id": message.get("message_id") or "",
                        "ad_id": message.get("ad_id") or "",
                        "sender_id": message.get("sender_id") or "",
                        "sender_name": message.get("sender_name") or "",
                        "direction": message.get("direction") or "",
                        "text": message.get("text") or "",
                        "timestamp": message["timestamp"],
                        "attachment": message.get("attachment") or "",
                        "identity_quality": message.get("identity_quality") or "native",
                        "first_seen_at": now,
                        "display_time": message.get("display_time") or "",
                        "timestamp_quality": message.get("timestamp_quality") or "unknown",
                    }
                    new_message_rows.append(
                        row_from_mapping(message_headers, values)
                    )

                data_updates = []

                if new_message_rows:
                    start = max(2, len(message_data) + 1)
                    end = start + len(new_message_rows) - 1
                    data_updates.append({
                        "range": (
                            f"{quote_sheet_title('Messages')}!A{start}:"
                            f"{column_letter(len(message_headers))}{end}"
                        ),
                        "values": new_message_rows,
                    })

                chat_headers = headers["Chats"]
                chat_map = {name: i for i, name in enumerate(chat_headers)}
                chat_data = self._read_sheet("Chats")
                chat_index = {}
                for row_number, row in enumerate(chat_data[1:], start=2):
                    if len(row) > chat_map["chat_id"] and row[chat_map["chat_id"]]:
                        chat_index[str(row[chat_map["chat_id"]])] = (row_number, row)

                chat_inserts = []
                inserted_chat_positions = {}
                for chat in chats:
                    chat_id = str(chat.get("chat_id") or "")
                    if not chat_id:
                        continue

                    old_entry = chat_index.get(chat_id)
                    row = list(old_entry[1]) if old_entry else [""] * len(chat_headers)
                    row.extend([""] * (len(chat_headers) - len(row)))

                    def old_value(key: str) -> Any:
                        return row[chat_map[key]] if key in chat_map else ""
                    metadata = chat.get("metadata") or {}
                    metadata_json = (
                        json.dumps(metadata, ensure_ascii=False)
                        if metadata else (old_value("metadata_json") or "{}")
                    )
                    values = {
                        "chat_id": chat_id,
                        "ad_id": chat.get("ad_id") or old_value("ad_id"),
                        "contact_name": chat.get("contact_name") or old_value("contact_name"),
                        "last_message_at": chat.get("last_message_at") or old_value("last_message_at"),
                        "metadata_json": metadata_json,
                        "updated_at": now,
                    }
                    for key, value in values.items():
                        if key in chat_map:
                            row[chat_map[key]] = value

                    if old_entry and old_entry[0] == -1:
                        # The same chat appeared more than once in this batch.
                        chat_inserts[inserted_chat_positions[chat_id]] = row
                        chat_index[chat_id] = (-1, row)
                    elif old_entry:
                        row_number = old_entry[0]
                        data_updates.append({
                            "range": (
                                f"{quote_sheet_title('Chats')}!A{row_number}:"
                                f"{column_letter(len(chat_headers))}{row_number}"
                            ),
                            "values": [row],
                        })
                        chat_index[chat_id] = (row_number, row)
                    else:
                        inserted_chat_positions[chat_id] = len(chat_inserts)
                        chat_inserts.append(row)
                        chat_index[chat_id] = (-1, row)

                if chat_inserts:
                    start = max(2, len(chat_data) + 1)
                    end = start + len(chat_inserts) - 1
                    data_updates.append({
                        "range": (
                            f"{quote_sheet_title('Chats')}!A{start}:"
                            f"{column_letter(len(chat_headers))}{end}"
                        ),
                        "values": chat_inserts,
                    })

                log_headers = headers["SyncLog"]
                log_data = self._read_sheet("SyncLog")
                log_values = {
                    "run_id": payload["run_id"],
                    "source": payload["source"],
                    "started_at": payload.get("started_at") or "",
                    "finished_at": now,
                    "chats_received": len(chats),
                    "messages_received": len(messages),
                    "messages_inserted": len(new_message_rows),
                    "status": "success",
                }
                log_row = row_from_mapping(log_headers, log_values)
                log_row_number = max(2, len(log_data) + 1)
                data_updates.append({
                    "range": (
                        f"{quote_sheet_title('SyncLog')}!A{log_row_number}:"
                        f"{column_letter(len(log_headers))}{log_row_number}"
                    ),
                    "values": [log_row],
                })

                if data_updates:
                    (
                        self.service.spreadsheets()
                        .values()
                        .batchUpdate(
                            spreadsheetId=self.spreadsheet_id,
                            body={
                                "valueInputOption": "RAW",
                                "data": data_updates,
                            },
                        )
                        .execute()
                    )

                return {
                    "ok": True,
                    "run_id": payload["run_id"],
                    "messages_received": len(messages),
                    "messages_inserted": len(new_message_rows),
                    "messages_skipped": len(messages) - len(new_message_rows),
                    "chats_received": len(chats),
                }

            except GoogleSheetsError:
                raise
            except Exception as exc:
                raise GoogleSheetsError(
                    f"ارسال مستقیم به Google Sheets ناموفق بود: {exc}"
                ) from exc
