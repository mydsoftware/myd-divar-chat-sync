from datetime import datetime, timezone

import httpx
import pytest

from myd_chat_sync.gateway import GatewayError, SheetsGateway
from myd_chat_sync.models import MessageRecord, SyncBatch


def test_gateway_sends_secret_in_body_not_url_or_headers(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        request = httpx.Request("POST", url)
        return httpx.Response(200, json={"ok": True, "messages_inserted": 1}, request=request)

    monkeypatch.setattr("myd_chat_sync.gateway.httpx.post", fake_post)
    batch = SyncBatch(
        source="windows",
        run_id="run-1",
        messages=[MessageRecord(
            chat_id="chat-1", message_key="key-1",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            text="hello",
        )],
    )
    result = SheetsGateway("https://example.test/exec", "secret-value").push(batch)

    assert result["ok"] is True
    assert captured["url"] == "https://example.test/exec"
    assert captured["json"]["auth_token"] == "secret-value"
    assert "Authorization" not in captured.get("headers", {})


def test_gateway_requires_endpoint_and_token(monkeypatch):
    monkeypatch.delenv("MYD_SYNC_ENDPOINT", raising=False)
    monkeypatch.delenv("MYD_SYNC_TOKEN", raising=False)
    with pytest.raises(GatewayError):
        SheetsGateway()
