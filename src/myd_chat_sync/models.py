"""Validated, platform-neutral chat and message contracts."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    chat_id: str = Field(min_length=1)
    ad_id: str | None = None
    contact_name: str | None = None
    last_message_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class MessageRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    chat_id: str = Field(min_length=1)
    message_id: str | None = None
    message_key: str = Field(min_length=1)
    ad_id: str | None = None
    sender_id: str | None = None
    sender_name: str | None = None
    direction: str | None = None
    text: str = ""
    timestamp: datetime
    attachment: str | None = None
    identity_quality: str = "native"

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class SyncBatch(BaseModel):
    schema_version: int = 1
    source: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    chats: list[ChatRecord] = Field(default_factory=list)
    messages: list[MessageRecord] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
