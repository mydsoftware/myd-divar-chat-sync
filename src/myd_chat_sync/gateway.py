"""HTTP client for the atomic Google Apps Script gateway."""
from __future__ import annotations

import os
import httpx
from .models import SyncBatch


class GatewayError(RuntimeError):
    pass


class SheetsGateway:
    def __init__(self, endpoint: str | None = None, token: str | None = None):
        self.endpoint = endpoint or os.getenv("MYD_SYNC_ENDPOINT", "")
        self.token = token or os.getenv("MYD_SYNC_TOKEN", "")
        if not self.endpoint or not self.token:
            raise GatewayError("MYD_SYNC_ENDPOINT و MYD_SYNC_TOKEN باید تنظیم شوند.")

    def push(self, batch: SyncBatch) -> dict:
        try:
            response = httpx.post(
                self.endpoint,
                json=batch.model_dump(mode="json"),
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=60.0,
                follow_redirects=True,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GatewayError(f"ارسال به دروازه Google Sheets ناموفق بود: {exc}") from exc
        if payload.get("ok") is not True:
            raise GatewayError(payload.get("error", "پاسخ نامعتبر از دروازه"))
        return payload
