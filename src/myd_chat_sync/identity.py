"""Stable message identity helpers."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .models import MessageRecord


def make_message_key(
    chat_id: str,
    message_id: str | None,
    *,
    sender_id: str | None = None,
    text: str = "",
    timestamp: datetime | None = None,
    attachment: str | None = None,
) -> tuple[str, str]:
    """Return (key, quality). Native IDs are preferred; fallback is deterministic, not guaranteed unique."""
    if message_id:
        raw = f"divar:{chat_id}:{message_id}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest(), "native"

    ts = timestamp or datetime.fromtimestamp(0, tz=timezone.utc)
    payload = {
        "chat_id": chat_id,
        "sender_id": sender_id or "",
        "text": " ".join(text.split()),
        "timestamp": ts.astimezone(timezone.utc).isoformat(),
        "attachment": attachment or "",
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest(), "fallback"


def build_message(**kwargs) -> MessageRecord:
    key, quality = make_message_key(
        kwargs["chat_id"], kwargs.get("message_id"),
        sender_id=kwargs.get("sender_id"), text=kwargs.get("text", ""),
        timestamp=kwargs.get("timestamp"), attachment=kwargs.get("attachment"),
    )
    return MessageRecord(**kwargs, message_key=key, identity_quality=quality)
