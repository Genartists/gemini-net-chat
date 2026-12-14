# gemini-net-chat

3-tier networked AI chat relay built for **CPAN-226: Network Programming** (Humber Polytechnic).

```text
Tier 1 (LAN Clients: Python CLI & React Web UI)
   ── HTTP/JSON + SSE (TCP 8000) ──▶
Tier 2 (FastAPI + Uvicorn Relay, SQLite telemetry, DNS/TCP/TLS probe, .env key vault)
   ── HTTPS / TLS 1.3 (TCP 443) ──▶
Tier 3 (Google Gemini API — gemini-4-hydrogen Interactions API)
```

For the labeled network topology diagram and UI/CLI captures, see [docs/architechture.png](docs/architechture.png)

## Quick Start (Git Bash on Windows)

### 1. Backend & CLI Setup

```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
# Add your Google AI Studio GEMINI_API_KEY to .env
```

### 2. Build the Web UI

```bash
cd web
npm install
npm run build
cd ..
```

### 3. Run the Relay Server

```bash
source .venv/Scripts/activate
uvicorn server.main:app --host 0.0.0.0 --port 8000
```

When `web/dist/` exists, FastAPI serves both the API and Web UI on port `8000`:

- Web UI: `http://localhost:8000` (or `http://<HOST_LAN_IP>:8000` from another device on the same LAN)
- Interactive Swagger docs: `http://localhost:8000/docs`

### 4. Run the Python CLI Client

```bash
# Same machine
python -m client.cli_client

# Second laptop on the same LAN (no .env or API key needed on client)
python -m client.cli_client --server http://<HOST_LAN_IP>:8000
```

CLI commands: `/diag`, `/history`, `/stats`, `/new`, `/help`, `/exit` (pass `--no-stream` for REST JSON instead of SSE).

### Frontend Dev Mode (Optional Hot Reload)

Run `uvicorn` in one terminal and Vite in a second terminal (`http://localhost:5173`, proxying `/api` to `127.0.0.1:8000`):

```bash
cd web && npm run dev
```

## API Endpoints

| Method & Path           | Response | Purpose                                                                               |
| :---------------------- | :------- | :------------------------------------------------------------------------------------ |
| `GET /api/health`       | JSON     | Liveness check, active model, and detected server LAN IP                              |
| `GET /api/diagnostics`  | JSON     | Live DNS lookup, TCP 3-way handshake, TLS 1.3 cipher & X.509 cert probe (`:443`)      |
| `POST /api/chat`        | JSON     | Single-turn or multi-turn chat (`session_id` auto-chains `previous_interaction_id`)   |
| `POST /api/chat/stream` | SSE      | Live streamed token deltas (`data: <json>\n\n`) with latency/token telemetry          |
| `GET /api/history`      | JSON     | Persisted SQLite exchanges (`chat_history.db`), client IPs, avg RTT, and token totals |

## Verification

```bash
# Backend, SQLite, diagnostics, and CLI unit/integration tests (offline-safe)
pytest -v

# Frontend typecheck, production bundle, ESLint, and Chromium E2E tests
cd web
npm run build
npm run lint
npm run test:e2e
```

## Key Implementation Conventions & Gotchas

- **Secret isolation:** `GEMINI_API_KEY` stays strictly in `.env` on the Tier 2 host. Clients communicate only with the relay over LAN port `8000`.
- **SDK error mapping:** `google-genai` Interactions raises `google.genai._interactions_errors` (via internal `httpx2`); `server/gemini_service.py` translates all SDK errors into `GeminiServiceError` so routes return clean `429`/`502`/`503`/`504` responses.
- **Windows Vite proxy:** `web/vite.config.ts` uses Vite 8's native `fetch` (`undici`) proxy and strips Vite's forced `connection: close` header to avoid Windows Uvicorn IOCP `ECONNRESET` resets.
- **SQLite handles on Windows:** `server/database.py` explicitly closes connections in `finally` so `chat_history.db` stays readable in _DB Browser for SQLite_ while the server runs.
- **Demo recording script:** With the relay running on `127.0.0.1:8000`, `cd web && node scripts/record-demo.mjs` records a 720p presentation video and captures report screenshots.
