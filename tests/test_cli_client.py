import json

import httpx
import pytest
from rich.console import Console

from client.cli_client import (
    RelayClient,
    RelayClientError,
    handle_command,
    send_and_render,
)


def _make_client(handler) -> RelayClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(base_url="http://testserver", transport=transport)
    return RelayClient("http://testserver", http_client=http_client)


def test_relay_client_health_and_diagnostics() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/health":
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "model": "gemini-4-hydrogen",
                    "lan_ip": "192.168.1.133",
                    "timestamp": "2026-12-13T22:00:00+00:00",
                },
            )
        if request.url.path == "/api/diagnostics":
            return httpx.Response(
                200,
                json={
                    "target_host": "generativelanguage.googleapis.com",
                    "target_port": 443,
                    "reachable": True,
                    "resolved_ip": "172.217.117.4",
                    "dns_ms": 15.0,
                    "tcp_connect_ms": 12.5,
                    "tls_handshake_ms": 34.0,
                    "total_ms": 61.5,
                    "tls_version": "TLSv1.3",
                    "cipher_name": "TLS_AES_256_GCM_SHA384",
                    "cipher_bits": 256,
                    "cert_issuer": "Google Trust Services",
                    "cert_not_after": "Feb 22 08:36:11 2027 GMT",
                    "error": None,
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        assert client.health()["lan_ip"] == "192.168.1.133"
        console = Console(record=True, width=120)
        new_sess, keep = handle_command(
            "/diag", client=client, console=console, session_id="cli-1"
        )
        assert new_sess == "cli-1"
        assert keep is True
        output = console.export_text()
        assert "172.217.117.4" in output
        assert "TLSv1.3" in output
        assert "Google Trust Services" in output


def test_cli_commands_history_stats_new_help_exit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/history":
            return httpx.Response(
                200,
                json={
                    "total_messages": 2,
                    "avg_latency_ms": 180.5,
                    "total_tokens": 95,
                    "messages": [
                        {
                            "id": 1,
                            "session_id": "cli-1",
                            "client_ip": "192.168.1.40",
                            "prompt": "What is DNS?",
                            "reply": "Domain Name System",
                            "model": "gemini-4-hydrogen",
                            "interaction_id": "int_1",
                            "latency_ms": 180.5,
                            "total_tokens": 95,
                        }
                    ],
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        console = Console(record=True, width=120)

        _, keep = handle_command("/history", client=client, console=console, session_id="cli-1")
        assert keep is True
        assert "192.168.1.40" in console.export_text()

        _, keep = handle_command("/stats", client=client, console=console, session_id="cli-1")
        assert keep is True
        stats_out = console.export_text()
        assert "180.5 ms" in stats_out
        assert "95" in stats_out

        new_session, keep = handle_command("/new", client=client, console=console, session_id="cli-1")
        assert keep is True
        assert new_session != "cli-1"
        assert new_session.startswith("cli-")

        _, keep = handle_command("/help", client=client, console=console, session_id=new_session)
        assert keep is True

        _, keep = handle_command("/exit", client=client, console=console, session_id=new_session)
        assert keep is False


def test_send_and_render_sse_stream_and_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat/stream":
            sse_body = "".join(
                [
                    f"data: {json.dumps({'type': 'delta', 'text': 'Hello '})}\n\n",
                    f"data: {json.dumps({'type': 'delta', 'text': 'LAN!'})}\n\n",
                    f"data: {json.dumps({'type': 'done', 'interaction_id': 'int_s', 'session_id': 'cli-sse', 'model': 'gemini-4-hydrogen', 'latency_ms': 142.0, 'usage': {'total_tokens': 25}})}\n\n",
                ]
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=sse_body,
            )
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "reply": "JSON OK",
                    "interaction_id": "int_j",
                    "session_id": "cli-json",
                    "model": "gemini-4-hydrogen",
                    "latency_ms": 99.0,
                    "usage": {"total_tokens": 11},
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        console = Console(record=True, width=120)

        sid = send_and_render(
            "Hi", client=client, console=console, session_id="cli-sse", use_stream=True
        )
        assert sid == "cli-sse"
        out = console.export_text()
        assert "Hello LAN!" in out
        assert "142 ms" in out
        assert "25 tok" in out

        sid2 = send_and_render(
            "Ping", client=client, console=console, session_id="cli-json", use_stream=False
        )
        assert sid2 == "cli-json"
        out2 = console.export_text()
        assert "JSON OK" in out2
        assert "99 ms" in out2


def test_error_handling_http_and_stream_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(503, json={"detail": "Unable to reach Gemini API"})
        if request.url.path == "/api/chat/stream":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=f"data: {json.dumps({'type': 'error', 'message': 'Rate limit hit'})}\n\n",
            )
        raise httpx.ConnectError("Connection refused", request=request)

    with _make_client(handler) as client:
        with pytest.raises(RelayClientError, match="Unable to reach Gemini API"):
            client.chat("Hi", "cli-1")

        console = Console(record=True, width=120)
        with pytest.raises(RelayClientError, match="Rate limit hit"):
            send_and_render(
                "Hi", client=client, console=console, session_id="cli-1", use_stream=True
            )

        with pytest.raises(RelayClientError, match="Connection error"):
            client.health()
