import socket
import ssl

import pytest

from server import network_diag


def test_run_diagnostics_success_with_mocked_sockets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeRawSocket:
        def close(self) -> None:
            pass

    class FakeTLSSocket:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def version(self) -> str:
            return "TLSv1.3"

        def cipher(self) -> tuple[str, str, int]:
            return ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)

        def getpeercert(self) -> dict[str, object]:
            return {
                "subject": ((("commonName", "*.googleapis.com"),),),
                "issuer": ((("organizationName", "Google Trust Services"),),),
                "notAfter": "Dec 31 23:59:59 2027 GMT",
            }

    class FakeSSLContext:
        def wrap_socket(self, sock, server_hostname: str):
            assert server_hostname == "generativelanguage.googleapis.com"
            return FakeTLSSocket()

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type=0: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("142.250.65.234", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("142.250.65.234", 443)),
        ],
    )
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda addr, timeout=5.0: FakeRawSocket(),
    )
    monkeypatch.setattr(ssl, "create_default_context", lambda: FakeSSLContext())

    result = network_diag.run_diagnostics()
    assert result["reachable"] is True
    assert result["resolved_ip"] == "142.250.65.234"
    assert result["resolved_ips"] == ["142.250.65.234"]
    assert result["tls_version"] == "TLSv1.3"
    assert result["cipher_name"] == "TLS_AES_256_GCM_SHA384"
    assert result["cipher_bits"] == 256
    assert result["cert_subject"] == "*.googleapis.com"
    assert result["cert_issuer"] == "Google Trust Services"
    assert result["error"] is None
    assert isinstance(result["dns_ms"], float)
    assert isinstance(result["tcp_connect_ms"], float)
    assert isinstance(result["tls_handshake_ms"], float)
    assert isinstance(result["total_ms"], float)


def test_run_diagnostics_handles_dns_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_dns(*args, **kwargs):
        raise socket.gaierror(11001, "getaddrinfo failed")

    monkeypatch.setattr(socket, "getaddrinfo", fail_dns)

    result = network_diag.run_diagnostics()
    assert result["reachable"] is False
    assert result["resolved_ip"] is None
    assert "getaddrinfo failed" in str(result["error"])
    assert isinstance(result["total_ms"], float)
