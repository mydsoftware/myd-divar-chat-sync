"""Read-only client for the documented Kenar conversation endpoint."""
from __future__ import annotations

from urllib.parse import quote

import httpx


class KenarAPIError(RuntimeError):
    def __init__(self, status_code: int | None, code: str):
        self.status_code = status_code
        self.code = code
        super().__init__(f"Kenar API request failed: {code} (HTTP {status_code})")


class KenarClient:
    """Fetch a conversation when its ID and the required grants are available."""

    def __init__(
        self,
        api_key: str,
        access_token: str,
        *,
        base_url: str = "https://open-api.divar.ir",
        timeout: float = 30.0,
    ):
        if not api_key or not access_token:
            raise ValueError("DIVAR_API_KEY و DIVAR_ACCESS_TOKEN الزامی هستند.")
        self.api_key = api_key
        self.access_token = access_token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def get_conversation(self, conversation_id: str) -> dict:
        if not conversation_id or not conversation_id.strip():
            raise ValueError("conversation_id خالی است.")
        url = (
            f"{self.base_url}/v1/open-platform/chat/conversations/"
            f"{quote(conversation_id.strip(), safe='')}"
        )
        headers = {
            "X-API-Key": self.api_key,
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        }
        try:
            response = httpx.get(url, headers=headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            # Do not include request headers, tokens, or response bodies in logs.
            raise KenarAPIError(None, type(exc).__name__) from exc

        if response.status_code == 401:
            raise KenarAPIError(401, "authentication_failed_or_token_expired")
        if response.status_code == 403:
            raise KenarAPIError(403, "required_api_key_permission_or_oauth_scope_missing")
        if response.status_code == 404:
            raise KenarAPIError(404, "conversation_not_found_or_not_accessible")
        if response.status_code == 429:
            raise KenarAPIError(429, "rate_limited")
        if response.status_code >= 400:
            raise KenarAPIError(response.status_code, "http_error")

        try:
            payload = response.json()
        except ValueError as exc:
            raise KenarAPIError(response.status_code, "invalid_json") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
            raise KenarAPIError(response.status_code, "unexpected_response_schema")
        return payload
