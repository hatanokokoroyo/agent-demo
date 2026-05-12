from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_check(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_session_rest_surface(client: TestClient) -> None:
    create_response = client.post(
        "/api/sessions",
        json={
            "title": "Planning Session",
            "model": "deepseek-chat",
            "working_directory": "/tmp/agent-demo",
            "environment_json": {"FOO": "bar"},
        },
    )

    assert create_response.status_code == 201
    created = create_response.json()
    session_id = created["id"]

    assert created["title"] == "Planning Session"
    assert created["model"] == "deepseek-chat"
    assert created["working_directory"] == "/tmp/agent-demo"
    assert created["environment_json"] == {"FOO": "bar"}

    list_response = client.get("/api/sessions")
    assert list_response.status_code == 200
    listed = list_response.json()["items"]

    assert len(listed) == 1
    assert listed[0]["id"] == session_id

    detail_response = client.get(f"/api/sessions/{session_id}")
    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == session_id

    history_response = client.get(f"/api/sessions/{session_id}/history")
    assert history_response.status_code == 200
    history = history_response.json()

    assert history["session"]["id"] == session_id
    assert history["messages"] == []
    assert history["confirmation_requests"] == []
    assert history["command_executions"] == []
    assert history["trust_rules"] == []
    assert history["pending_confirmation"] is None


def test_missing_session_returns_404(client: TestClient) -> None:
    response = client.get("/api/sessions/missing-session-id")

    assert response.status_code == 404