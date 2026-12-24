"""Convert a documented Kenar conversation response to the shared sync contract."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from myd_chat_sync.identity import build_message
from myd_chat_sync.models import ChatRecord, SyncBatch


def parse_divar_timestamp(value: Any) -> datetime:
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 100_000_000_000_000:
            number /= 1_000_000  # Unix microseconds (used by event payloads)
        elif number > 100_000_000_000:
            number /= 1_000  # Unix milliseconds
        return datetime.fromtimestamp(number, tz=timezone.utc)

    if isinstance(value, str):
        raw = value.strip()
        if raw.isdigit():
            return parse_divar_timestamp(int(raw))
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    raise ValueError("فرمت زمان پیام پشتیبانی نمی‌شود.")


def conversation_to_batch(
    payload: dict,
    *,
    source: str,
    run_id: str | None = None,
) -> SyncBatch:
    conversation = payload.get("conversation") or {}
    chat_id = str(conversation.get("id") or "").strip()
    if not chat_id:
        raise ValueError("پاسخ Kenar فاقد conversation.id است.")

    post_token = conversation.get("post_token")
    messages = []
    for item in payload.get("messages") or []:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        timestamp_value = item.get("sent_at")
        if timestamp_value is None:
            continue
        sender = item.get("sender") or {}
        timestamp = parse_divar_timestamp(timestamp_value)
        messages.append(build_message(
            chat_id=chat_id,
            message_id=item.get("id"),
            ad_id=post_token,
            sender_id=sender.get("id"),
            sender_name=sender.get("name"),
            direction=sender.get("side"),
            text=str(text or ""),
            timestamp=timestamp,
        ))

    chat = ChatRecord(
        chat_id=chat_id,
        ad_id=post_token,
        metadata={"conversation_type": conversation.get("type")},
    )
    return SyncBatch(
        source=source,
        run_id=run_id or str(uuid4()),
        chats=[chat],
        messages=messages,
    )
