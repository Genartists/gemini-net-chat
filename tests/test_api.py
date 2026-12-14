import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from server import database, main
from server.gemini_service import GeminiServiceError


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_chat.db"
    monkeypatch.setattr(database, "DEFAULT_DB_PATH", db_file)
    database.init_db(db_file)
    return db_file


client = TestClient(main.app)


def test_health_check() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["model"]
    assert body["lan_ip"]
    assert body["timestamp"]


def test_diagnostics_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        main,
        "run_diagnostics",
        lambda: {
            "target_host": "generativelanguage.googleapis.com",
            "target_port": 443,
            "reachable": True,
            "resolved_ip": "142.250.65.234",
            "resolved_ips": ["142.250.65.234"],
            "dns_ms": 12.4,
            "tcp_connect_ms": 18.1,
            "tls_handshake_ms": 25.6,
            "total_ms": 56.1,
            "tls_version": "TLSv1.3",
            "cipher_name": "TLS_AES_256_GCM_SHA384",
            "cipher_bits": 256,
            "cert_subject": "*.googleapis.com",
            "cert_issuer": "Google Trust Services",
            "cert_not_after": "Dec 31 23:59:59 2027 GMT",
            "error": None,
            "timestamp": "2026-12-13T21:00:00+00:00",
        },
    )

    response = client.get("/api/diagnostics")
    assert response.status_code == 200
    body = response.json()
    assert body["reachable"] is True
    assert body["tls_version"] == "TLSv1.3"
    assert body["resolved_ip"] == "142.250.65.234"


def test_chat_rejects_empty_prompt() -> None:
    response = client.post("/api/chat", json={"prompt": ""})
    assert response.status_code == 422


def test_chat_saves_to_db_and_auto_chains_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_prev_ids: list[str | None] = []
    turn = 0

    async def fake_send_prompt(
        prompt: str,
        previous_interaction_id: str | None = None,
    ) -> dict[str, object]:
        nonlocal turn
        turn += 1
        seen_prev_ids.append(previous_interaction_id)
        return {
            "reply": f"Reply to {prompt}",
            "interaction_id": f"int_{turn}",
            "model": "gemini-4-hydrogen",
            "latency_ms": 100.0 * turn,
            "usage": {"input_tokens": 5, "output_tokens": 3, "total_tokens": 8},
        }

    monkeypatch.setattr(main, "send_prompt", fake_send_prompt)

    r1 = client.post("/api/chat", json={"prompt": "Hello", "session_id": "sess_1"})
    assert r1.status_code == 200
    assert r1.json()["interaction_id"] == "int_1"

    r2 = client.post("/api/chat", json={"prompt": "Follow up", "session_id": "sess_1"})
    assert r2.status_code == 200
    assert r2.json()["interaction_id"] == "int_2"
    assert seen_prev_ids == [None, "int_1"]

    hist = client.get("/api/history", params={"session_id": "sess_1"})
    assert hist.status_code == 200
    body = hist.json()
    assert body["total_messages"] == 2
    assert body["avg_latency_ms"] == 150.0
    assert body["total_tokens"] == 16
    assert body["messages"][0]["prompt"] == "Follow up"
    assert body["messages"][0]["client_ip"] == "testclient"


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (429, "Rate limit exceeded"),
        (503, "Unable to reach Gemini API"),
        (504, "Upstream Gemini request timed out"),
    ],
)
def test_chat_propagates_service_errors(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
    message: str,
) -> None:
    async def failing_send_prompt(**_: object) -> dict[str, object]:
        raise GeminiServiceError(status_code, message)

    monkeypatch.setattr(main, "send_prompt", failing_send_prompt)

    response = client.post("/api/chat", json={"prompt": "Hello"})
    assert response.status_code == status_code
    assert response.json() == {"detail": message}


def test_chat_stream_emits_sse_and_persists_exchange(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_stream_prompt(
        prompt: str,
        previous_interaction_id: str | None = None,
    ):
        assert prompt == "Count"
        assert previous_interaction_id is None
        yield {"type": "delta", "text": "1, "}
        yield {"type": "delta", "text": "2, 3"}
        yield {
            "type": "done",
            "interaction_id": "int_789",
            "model": "gemini-4-hydrogen",
            "latency_ms": 210.5,
            "usage": {"input_tokens": 4, "output_tokens": 5, "total_tokens": 9},
        }

    monkeypatch.setattr(main, "stream_prompt", fake_stream_prompt)

    events = []
    with client.stream(
        "POST",
        "/api/chat/stream",
        json={"prompt": "Count", "session_id": "sess_stream"},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

    assert [e["text"] for e in events if e["type"] == "delta"] == ["1, ", "2, 3"]
    assert events[-1]["session_id"] == "sess_stream"

    hist = client.get("/api/history", params={"session_id": "sess_stream"})
    assert hist.status_code == 200
    assert hist.json()["total_messages"] == 1
    assert hist.json()["messages"][0]["reply"] == "1, 2, 3"


def test_chat_stream_emits_error_event(monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing_stream_prompt(**_: object):
        raise GeminiServiceError(503, "Unable to reach Gemini API")
        yield  # pragma: no cover

    monkeypatch.setattr(main, "stream_prompt", failing_stream_prompt)

    events = []
    with client.stream("POST", "/api/chat/stream", json={"prompt": "Hi"}) as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

    assert events == [{"type": "error", "message": "Unable to reach Gemini API"}]
