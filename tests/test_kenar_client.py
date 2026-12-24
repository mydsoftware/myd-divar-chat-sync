from datetime import datetime, timezone

import httpx
import pytest

from myd_chat_sync.kenar_client import KenarAPIError, KenarClient


def test_get_conversation_uses_documented_auth_and_endpoint(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        request = httpx.Request("GET", url)
        return httpx.Response(
            200,
            json={"conversation": {"id": "c1"}, "messages": []},
            request=request,
        )

    monkeypatch.setattr("myd_chat_sync.kenar_client.httpx.get", fake_get)
    client = KenarClient("api-key", "access-token")
    result = client.get_conversation("conversation/id")

    assert result["conversation"]["id"] == "c1"
    assert captured["url"].endswith("/v1/open-platform/chat/conversations/conversation%2Fid")
    assert captured["headers"]["X-API-Key"] == "api-key"
    assert captured["headers"]["Authorization"] == "Bearer access-token"


def test_forbidden_scope_error_does_not_expose_secrets(monkeypatch):
    def fake_get(url, **kwargs):
        request = httpx.Request("GET", url)
        return httpx.Response(403, text="private response", request=request)

    monkeypatch.setattr("myd_chat_sync.kenar_client.httpx.get", fake_get)
    client = KenarClient("private-api-key", "private-token")
    with pytest.raises(KenarAPIError) as error:
        client.get_conversation("c1")

    assert error.value.code == "required_api_key_permission_or_oauth_scope_missing"
    assert "private-token" not in str(error.value)
    assert "private-api-key" not in str(error.value)


def test_empty_conversation_id_rejected():
    client = KenarClient("key", "token")
    with pytest.raises(ValueError):
        client.get_conversation(" ")
