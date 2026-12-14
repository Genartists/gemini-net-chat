from datetime import datetime, timezone
import socket
import ssl
import time

DEFAULT_TARGET_HOST = "generativelanguage.googleapis.com"
DEFAULT_TARGET_PORT = 443


def _cert_field(entries: tuple, key: str) -> str | None:
    for rdn in entries:
        for field_name, value in rdn:
            if field_name == key:
                return value
    return None


def run_diagnostics(
    host: str = DEFAULT_TARGET_HOST,
    port: int = DEFAULT_TARGET_PORT,
    timeout: float = 5.0,
) -> dict[str, object]:
    result: dict[str, object] = {
        "target_host": host,
        "target_port": port,
        "reachable": False,
        "resolved_ip": None,
        "resolved_ips": [],
        "dns_ms": None,
        "tcp_connect_ms": None,
        "tls_handshake_ms": None,
        "total_ms": None,
        "tls_version": None,
        "cipher_name": None,
        "cipher_bits": None,
        "cert_subject": None,
        "cert_issuer": None,
        "cert_not_after": None,
        "error": None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    total_start = time.perf_counter()

    try:
        dns_start = time.perf_counter()
        addr_info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        result["dns_ms"] = round((time.perf_counter() - dns_start) * 1000, 2)

        ips = list(dict.fromkeys(info[4][0] for info in addr_info))
        if not ips:
            result["error"] = "DNS lookup returned no addresses"
            return result

        result["resolved_ips"] = ips
        result["resolved_ip"] = ips[0]

        tcp_start = time.perf_counter()
        raw_sock = socket.create_connection((ips[0], port), timeout=timeout)
        result["tcp_connect_ms"] = round((time.perf_counter() - tcp_start) * 1000, 2)

        try:
            context = ssl.create_default_context()
            tls_start = time.perf_counter()
            with context.wrap_socket(raw_sock, server_hostname=host) as tls_sock:
                result["tls_handshake_ms"] = round(
                    (time.perf_counter() - tls_start) * 1000, 2
                )
                result["tls_version"] = tls_sock.version()

                cipher = tls_sock.cipher()
                if cipher:
                    result["cipher_name"] = cipher[0]
                    result["cipher_bits"] = cipher[2]

                cert = tls_sock.getpeercert() or {}
                result["cert_subject"] = _cert_field(cert.get("subject", ()), "commonName")
                issuer = cert.get("issuer", ())
                result["cert_issuer"] = _cert_field(
                    issuer, "organizationName"
                ) or _cert_field(issuer, "commonName")
                result["cert_not_after"] = cert.get("notAfter")
                result["reachable"] = True
        finally:
            raw_sock.close()
    except (socket.gaierror, TimeoutError, ssl.SSLError, OSError) as exc:
        result["error"] = str(exc)

    result["total_ms"] = round((time.perf_counter() - total_start) * 1000, 2)
    return result
