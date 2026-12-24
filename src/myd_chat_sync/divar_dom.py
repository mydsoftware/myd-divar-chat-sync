"""Normalize message exports captured from the authenticated Divar chat DOM."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .models import ChatRecord, MessageRecord, SyncBatch


def _parse_datetime(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("captured_at باید یک زمان ISO-8601 معتبر باشد.")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("فرمت captured_at معتبر نیست.") from exc
    if parsed.tzinfo is None:
        raise ValueError("captured_at باید timezone داشته باشد.")
    return parsed.astimezone(timezone.utc)


def _normalize_digits(value: str) -> str:
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return value.translate(table)


def _message_key(
    chat_id: str,
    *,
    message_id: str | None,
    sender: str,
    text: str,
    display_time: str,
    capture_date: str,
    occurrence: int,
) -> tuple[str, str]:
    if message_id:
        raw = f"divar:{chat_id}:{message_id}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest(), "native"

    payload = {
        "chat_id": chat_id,
        "sender": sender,
        "text": " ".join(text.split()),
        "display_time": _normalize_digits(display_time),
        "capture_date": capture_date,
        "occurrence": occurrence,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest(), "fallback_dom"


def dom_snapshot_to_batch(
    payload: dict[str, Any],
    *,
    source: str = "divar_dom",
    run_id: str | None = None,
) -> SyncBatch:
    """Convert the browser Console export into the shared SyncBatch contract.

    Divar's visible HH:mm label does not contain a date or timezone. The required
    timestamp field therefore records captured_at (observation time), while the
    original visible time is preserved separately as display_time.
    """
    if not isinstance(payload, dict):
        raise TypeError("ریشه snapshot پیام‌ها باید JSON object باشد.")

    chat_id = str(payload.get("conversation_id") or "").strip()
    if not chat_id:
        raise ValueError("فیلد conversation_id خالی است.")

    captured_at = _parse_datetime(payload.get("captured_at"))
    capture_date = captured_at.date().isoformat()
    raw_messages = payload.get("messages")
    if not isinstance(raw_messages, list):
        raise TypeError("فیلد messages باید آرایه باشد.")

    messages: list[MessageRecord] = []
    occurrences: defaultdict[tuple[str, str, str], int] = defaultdict(int)

    for position, item in enumerate(raw_messages):
        if not isinstance(item, dict):
            raise TypeError(f"پیام شماره {position} باید JSON object باشد.")

        text = str(item.get("text") or "").strip()
        sender = str(item.get("sender") or "").strip().lower()
        if not text:
            continue
        if sender not in {"peer", "self"}:
            raise ValueError(f"فرستنده پیام شماره {position} باید peer یا self باشد.")

        display_time = str(item.get("time") or "").strip()
        if not display_time:
            raise ValueError(f"زمان نمایشی پیام شماره {position} خالی است.")

        fingerprint = (sender, " ".join(text.split()), _normalize_digits(display_time))
        occurrence = occurrences[fingerprint]
        occurrences[fingerprint] += 1

        native_id = item.get("message_id") or item.get("id")
        message_id = str(native_id).strip() if native_id else None
        key, quality = _message_key(
            chat_id,
            message_id=message_id,
            sender=sender,
            text=text,
            display_time=display_time,
            capture_date=capture_date,
            occurrence=occurrence,
        )

        messages.append(MessageRecord(
            chat_id=chat_id,
            message_id=message_id,
            message_key=key,
            direction=sender,
            text=text,
            timestamp=captured_at,
            identity_quality=quality,
            display_time=display_time,
            source_index=item.get("index", position),
            cache_index=item.get("cache_index"),
            timestamp_quality="observed_at",
        ))

    chat = ChatRecord(
        chat_id=chat_id,
        metadata={
            "collection_method": "authenticated_divar_dom",
            "captured_at": captured_at.isoformat(),
            "message_count": len(messages),
            "timestamp_semantics": "capture_time_not_message_sent_time",
        },
    )
    return SyncBatch(
        source=source,
        run_id=run_id or str(uuid4()),
        chats=[chat],
        messages=messages,
        started_at=captured_at,
    )
