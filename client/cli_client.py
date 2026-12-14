import argparse
from collections.abc import Iterator
import json
import os
import sys
import uuid

import httpx
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

DEFAULT_SERVER_URL = os.getenv("RELAY_URL", "http://127.0.0.1:8000")


class RelayClientError(Exception):
    pass


def _extract_error(response: httpx.Response) -> str:
    try:
        data = response.json()
        detail = data.get("detail")
        if isinstance(detail, str):
            return detail
        if isinstance(detail, list) and detail:
            first = detail[0]
            if isinstance(first, dict) and "msg" in first:
                return str(first["msg"])
    except ValueError:
        pass
    return f"HTTP {response.status_code}"


class RelayClient:
    def __init__(
        self,
        base_url: str = DEFAULT_SERVER_URL,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "RelayClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, object] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> dict[str, object]:
        try:
            response = self._client.request(
                method,
                path,
                params=params,
                json=json_body,
            )
        except httpx.HTTPError as exc:
            raise RelayClientError(f"Connection error: {exc}") from exc

        if response.is_error:
            raise RelayClientError(_extract_error(response))
        return response.json()

    def health(self) -> dict[str, object]:
        return self._request_json("GET", "/api/health")

    def diagnostics(self) -> dict[str, object]:
        return self._request_json("GET", "/api/diagnostics")

    def history(
        self,
        *,
        session_id: str | None = None,
        limit: int = 10,
    ) -> dict[str, object]:
        params: dict[str, object] = {"limit": limit}
        if session_id:
            params["session_id"] = session_id
        return self._request_json("GET", "/api/history", params=params)

    def chat(self, prompt: str, session_id: str) -> dict[str, object]:
        return self._request_json(
            "POST",
            "/api/chat",
            json_body={"prompt": prompt, "session_id": session_id},
        )

    def stream_chat(
        self,
        prompt: str,
        session_id: str,
    ) -> Iterator[dict[str, object]]:
        try:
            with self._client.stream(
                "POST",
                "/api/chat/stream",
                json={"prompt": prompt, "session_id": session_id},
            ) as response:
                if response.is_error:
                    response.read()
                    raise RelayClientError(_extract_error(response))

                for line in response.iter_lines():
                    if line.startswith("data: "):
                        yield json.loads(line[6:])
        except httpx.HTTPError as exc:
            raise RelayClientError(f"Connection error: {exc}") from exc


def render_diagnostics(console: Console, data: dict[str, object]) -> None:
    status = "[green]Reachable[/green]" if data.get("reachable") else "[red]Unreachable[/red]"
    table = Table(title="Network Diagnostics (Tier 2 -> Tier 3)")
    table.add_column("Metric", style="cyan", no_wrap=True)
    table.add_column("Value")

    table.add_row("Target", f"{data.get('target_host')}:{data.get('target_port')}")
    table.add_row("Status", status)
    table.add_row("Resolved IP", str(data.get("resolved_ip") or "-"))
    table.add_row("DNS Lookup", f"{data['dns_ms']} ms" if data.get("dns_ms") is not None else "-")
    table.add_row("TCP Handshake", f"{data['tcp_connect_ms']} ms" if data.get("tcp_connect_ms") is not None else "-")
    table.add_row("TLS Handshake", f"{data['tls_handshake_ms']} ms" if data.get("tls_handshake_ms") is not None else "-")
    table.add_row("Total Probe", f"{data['total_ms']} ms" if data.get("total_ms") is not None else "-")
    table.add_row("TLS Version", str(data.get("tls_version") or "-"))
    cipher = data.get("cipher_name")
    bits = data.get("cipher_bits")
    table.add_row("Cipher", f"{cipher} ({bits}-bit)" if cipher else "-")
    table.add_row("Cert Issuer", str(data.get("cert_issuer") or "-"))
    table.add_row("Cert Expires", str(data.get("cert_not_after") or "-"))
    if data.get("error"):
        table.add_row("Error", f"[red]{data['error']}[/red]")

    console.print(table)


def render_history(console: Console, data: dict[str, object]) -> None:
    messages = data.get("messages") or []
    if not messages:
        console.print("[dim]No saved messages found.[/dim]")
        return

    table = Table(title=f"Recent Chat History ({data.get('total_messages', 0)} total)")
    table.add_column("ID", justify="right", style="dim")
    table.add_column("Session", style="cyan")
    table.add_column("Client IP")
    table.add_column("RTT", justify="right")
    table.add_column("Tokens", justify="right")
    table.add_column("Prompt")

    for msg in messages:
        prompt_text = str(msg.get("prompt", "")).replace("\n", " ")
        if len(prompt_text) > 48:
            prompt_text = f"{prompt_text[:45]}..."
        tokens = msg.get("total_tokens")
        table.add_row(
            str(msg.get("id", "")),
            str(msg.get("session_id", "")),
            str(msg.get("client_ip", "")),
            f"{float(msg.get('latency_ms', 0)):.0f} ms",
            str(tokens) if tokens is not None else "-",
            prompt_text,
        )

    console.print(table)


def render_stats(
    console: Console,
    overall: dict[str, object],
    session_data: dict[str, object],
    session_id: str,
) -> None:
    table = Table(title="Relay Telemetry Stats")
    table.add_column("Scope", style="cyan")
    table.add_column("Messages", justify="right")
    table.add_column("Avg RTT", justify="right")
    table.add_column("Total Tokens", justify="right")

    table.add_row(
        f"Session ({session_id})",
        str(session_data.get("total_messages", 0)),
        f"{float(session_data.get('avg_latency_ms', 0)):.1f} ms",
        str(session_data.get("total_tokens", 0)),
    )
    table.add_row(
        "All Sessions",
        str(overall.get("total_messages", 0)),
        f"{float(overall.get('avg_latency_ms', 0)):.1f} ms",
        str(overall.get("total_tokens", 0)),
    )
    console.print(table)


def render_help(console: Console) -> None:
    console.print(
        Panel(
            "/diag     Run live DNS, TCP, and TLS diagnostics\n"
            "/history  Show recent SQLite chat logs\n"
            "/stats    Show session & overall latency/token telemetry\n"
            "/new      Start a new conversation session\n"
            "/help     Show this command list\n"
            "/exit     Quit the CLI client",
            title="Commands",
            border_style="cyan",
        )
    )


def handle_command(
    command: str,
    *,
    client: RelayClient,
    console: Console,
    session_id: str,
) -> tuple[str, bool]:
    cmd = command.strip().lower()
    if cmd in {"/exit", "/quit", "exit", "quit"}:
        console.print("[dim]Goodbye.[/dim]")
        return session_id, False
    if cmd == "/help":
        render_help(console)
        return session_id, True
    if cmd == "/new":
        new_id = f"cli-{uuid.uuid4().hex[:8]}"
        console.print(f"[cyan]Started new session:[/cyan] {new_id}")
        return new_id, True
    if cmd == "/diag":
        with console.status("Running DNS/TCP/TLS probe..."):
            render_diagnostics(console, client.diagnostics())
        return session_id, True
    if cmd == "/history":
        render_history(console, client.history(limit=10))
        return session_id, True
    if cmd == "/stats":
        overall = client.history(limit=1)
        current = client.history(session_id=session_id, limit=1)
        render_stats(console, overall, current, session_id)
        return session_id, True

    console.print(f"[yellow]Unknown command:[/yellow] {command}. Type /help for options.")
    return session_id, True


def send_and_render(
    prompt: str,
    *,
    client: RelayClient,
    console: Console,
    session_id: str,
    use_stream: bool,
) -> str:
    if not use_stream:
        with console.status("Waiting for Gemini..."):
            result = client.chat(prompt, session_id)
        console.print(f"[bold green]Gemini:[/bold green] {result['reply']}")
        usage = result.get("usage") or {}
        tokens = usage.get("total_tokens")
        tok_part = f" | {tokens} tok" if tokens is not None else ""
        console.print(
            f"[dim][JSON | {float(result['latency_ms']):.0f} ms{tok_part} | {result['model']}][/dim]"
        )
        return str(result.get("session_id") or session_id)

    console.print("[bold green]Gemini:[/bold green] ", end="")
    done_event: dict[str, object] | None = None
    for event in client.stream_chat(prompt, session_id):
        event_type = event.get("type")
        if event_type == "delta":
            console.print(str(event.get("text", "")), end="", markup=False, highlight=False)
        elif event_type == "done":
            done_event = event
        elif event_type == "error":
            console.print()
            raise RelayClientError(str(event.get("message", "Stream error")))

    console.print()
    if done_event:
        usage = done_event.get("usage") or {}
        tokens = usage.get("total_tokens")
        tok_part = f" | {tokens} tok" if tokens is not None else ""
        console.print(
            f"[dim][SSE | {float(done_event['latency_ms']):.0f} ms{tok_part} | {done_event['model']}][/dim]"
        )
        return str(done_event.get("session_id") or session_id)
    return session_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Interactive CLI client for the gemini-net-chat 3-tier relay."
    )
    parser.add_argument(
        "--server",
        default=DEFAULT_SERVER_URL,
        help="Relay server base URL (e.g. http://192.168.1.133:8000)",
    )
    parser.add_argument(
        "--session",
        default=None,
        help="Optional session ID to resume an existing conversation",
    )
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="Use REST JSON (/api/chat) instead of SSE streaming",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    console = Console()
    session_id = args.session or f"cli-{uuid.uuid4().hex[:8]}"
    use_stream = not args.no_stream

    with RelayClient(args.server) as client:
        try:
            health = client.health()
        except RelayClientError as exc:
            console.print(
                Panel(
                    f"[red]Could not reach relay server at {args.server}[/red]\n"
                    f"{exc}\n\n"
                    "Make sure the server is running:\n"
                    "  uvicorn server.main:app --host 0.0.0.0 --port 8000",
                    title="Connection Failed",
                    border_style="red",
                )
            )
            return 1

        mode_label = "SSE Stream" if use_stream else "REST JSON"
        console.print(
            Panel(
                f"Relay Server : [cyan]{args.server}[/cyan]\n"
                f"Server LAN IP: [green]{health.get('lan_ip')}[/green]\n"
                f"Model        : {health.get('model')}\n"
                f"Session ID   : {session_id}\n"
                f"Transport    : {mode_label}\n"
                f"Commands     : /diag, /history, /stats, /new, /help, /exit",
                title="gemini-net-chat CLI",
                border_style="green",
            )
        )

        while True:
            try:
                user_input = console.input("\n[bold cyan]You>[/bold cyan] ").strip()
            except (KeyboardInterrupt, EOFError):
                console.print("\n[dim]Goodbye.[/dim]")
                return 0

            if not user_input:
                continue

            try:
                if user_input.startswith("/") or user_input.lower() in {"exit", "quit"}:
                    session_id, keep_going = handle_command(
                        user_input,
                        client=client,
                        console=console,
                        session_id=session_id,
                    )
                    if not keep_going:
                        return 0
                else:
                    session_id = send_and_render(
                        user_input,
                        client=client,
                        console=console,
                        session_id=session_id,
                        use_stream=use_stream,
                    )
            except RelayClientError as exc:
                console.print(f"[red]Error:[/red] {exc}")


if __name__ == "__main__":
    sys.exit(main())
