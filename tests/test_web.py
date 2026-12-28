import json

from fastapi.testclient import TestClient

from myd_chat_sync.web import create_app


def batch():
    return {
        "schema_version": 1,
        "source": "synthetic-web-test",
        "run_id": "web-test-001",
        "chats": [{
            "chat_id": "web-chat-001",
            "ad_id": "web-ad-001",
            "contact_name": "مخاطب وب آزمایشی",
        }],
        "messages": [{
            "chat_id": "web-chat-001",
            "message_id": "web-message-001",
            "message_key": "web-message-key-001",
            "text": "پیام آزمایشی برای رابط وب",
            "timestamp": "2026-12-27T10:00:00Z",
            "direction": "incoming",
            "identity_quality": "native",
        }],
        "started_at": "2026-12-27T10:01:00Z",
    }


def test_dashboard_and_health_endpoint(tmp_path):
    client = TestClient(create_app(tmp_path / "archive.db"), base_url="http://127.0.0.1")
    response = client.get("/")
    assert response.status_code == 200
    assert "MYD Divar Chat Manager" in response.text
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["counts"] == {
        "chats": 0, "messages": 0, "import_archives": 0
    }


def test_upload_search_and_message_browsing(tmp_path):
    client = TestClient(create_app(tmp_path / "archive.db"), base_url="http://127.0.0.1")
    response = client.post(
        "/api/import",
        files={"file": ("sample.json", json.dumps(batch(), ensure_ascii=False),
                        "application/json")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["result"]["messages_inserted"] == 1

    chats = client.get("/api/chats?q=" + "آزمایشی")
    assert chats.status_code == 200
    assert chats.json()["total"] == 1
    assert chats.json()["items"][0]["chat_id"] == "web-chat-001"

    messages = client.get("/api/chats/web-chat-001/messages")
    assert messages.status_code == 200
    assert messages.json()["total"] == 1
    assert messages.json()["items"][0]["text"] == "پیام آزمایشی برای رابط وب"


def test_invalid_json_is_rejected_without_partial_import(tmp_path):
    client = TestClient(create_app(tmp_path / "archive.db"), base_url="http://127.0.0.1")
    response = client.post(
        "/api/import",
        files={"file": ("bad.json", "{broken", "application/json")},
    )
    assert response.status_code == 422
    assert client.get("/api/health").json()["counts"]["chats"] == 0


def test_non_json_file_is_rejected(tmp_path):
    client = TestClient(create_app(tmp_path / "archive.db"), base_url="http://127.0.0.1")
    response = client.post(
        "/api/import",
        files={"file": ("notes.txt", "not json", "text/plain")},
    )
    assert response.status_code == 415


def test_cross_origin_upload_is_rejected(tmp_path):
    client = TestClient(create_app(tmp_path / "archive.db"), base_url="http://127.0.0.1")
    response = client.post(
        "/api/import",
        headers={"origin": "http://attacker.example"},
        files={"file": ("sample.json", json.dumps(batch()), "application/json")},
    )
    assert response.status_code == 403
    assert client.get("/api/health").json()["counts"]["chats"] == 0


def test_unknown_chat_returns_404(tmp_path):
    client = TestClient(create_app(tmp_path / "archive.db"), base_url="http://127.0.0.1")
    response = client.get("/api/chats/missing/messages")
    assert response.status_code == 404


def test_upload_size_limit_is_enforced(tmp_path):
    app = create_app(tmp_path / "archive.db")
    app.state.max_import_bytes = 12
    client = TestClient(app, base_url="http://127.0.0.1")
    response = client.post(
        "/api/import",
        files={"file": ("large.json", json.dumps(batch()), "application/json")},
    )
    assert response.status_code == 413
    assert client.get("/api/health").json()["counts"]["chats"] == 0
