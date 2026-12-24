"""Parse the visible Divar /chat page snapshot into stable conversation IDs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit


def extract_conversations(snapshot: dict[str, Any]) -> list[dict[str, str]]:
    """Extract unique conversation links from the observed page-structure JSON.

    The inbox uses anchors inside a virtualized scroll region. It does not expose
    them as listing links, so this intentionally reads the captured controls list.
    """
    candidates: list[dict[str, str]] = []
    controls = snapshot.get("controls") or []
    if not isinstance(controls, list):
        raise ValueError("ساختار controls در snapshot معتبر نیست.")

    for control in controls:
        if not isinstance(control, dict):
            continue
        href = str(control.get("href") or "").strip()
        if not href:
            continue

        parsed = urlsplit(href)
        path = unquote(parsed.path).rstrip("/")
        prefix = "/chat/"
        if not path.startswith(prefix):
            continue

        conversation_id = path[len(prefix):]
        if not conversation_id or "/" in conversation_id or conversation_id == "postchi":
            continue

        candidates.append({
            "conversation_id": conversation_id,
            "href": href,
            "preview": " ".join(str(control.get("text") or "").split()),
        })

    # Preserve page order while removing duplicate links.
    unique: dict[str, dict[str, str]] = {}
    for item in candidates:
        unique.setdefault(item["conversation_id"], item)
    return list(unique.values())


def load_snapshot(path: str | Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"خواندن snapshot ناموفق بود: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("ریشه فایل snapshot باید یک JSON object باشد.")
    return data


def write_manifest(conversations: list[dict[str, str]], output: str | Path) -> None:
    payload = {
        "schema_version": 1,
        "source": "divar_chat_page_snapshot",
        "conversation_count": len(conversations),
        "conversations": conversations,
    }
    Path(output).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
