from datetime import datetime

import pytest
from pydantic import ValidationError

from myd_chat_sync.models import MessageRecord


def test_naive_timestamp_becomes_utc():
    item = MessageRecord(chat_id="c", message_key="k", timestamp=datetime(2026, 1, 1))
    assert item.timestamp.tzinfo is not None


def test_missing_chat_id_rejected():
    with pytest.raises(ValidationError):
        MessageRecord(chat_id="", message_key="k", timestamp=datetime(2026, 1, 1))
