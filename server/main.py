import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import uuid

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from server.database import get_history, get_last_interaction_id, init_db, save_exchange
from server.gemini_service import (
    DEFAULT_MODEL,
    GeminiServiceError,
    send_prompt,
    stream_prompt,
)
from server.network_diag import run_diagnostics
from server.schemas import (
    ChatRequest,
    ChatResponse,
    DiagnosticsResponse,
    HealthResponse,
    HistoryResponse,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="Gemini Net Chat Relay", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.get("/api/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        model=DEFAULT_MODEL,
        lan_ip=_get_lan_ip(),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/api/diagnostics", response_model=DiagnosticsResponse)
async def diagnostics() -> DiagnosticsResponse:
    result = await asyncio.to_thread(run_diagnostics)
    return DiagnosticsResponse(**result)


@app.get("/api/history", response_model=HistoryResponse)
async def history(
    session_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> HistoryResponse:
    data = get_history(session_id=session_id, limit=limit)
    return HistoryResponse(**data)


@app.post("/api/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    session_id = payload.session_id or uuid.uuid4().hex[:12]
    previous_id = payload.previous_interaction_id or get_last_interaction_id(session_id)

    try:
        result = await send_prompt(
            prompt=payload.prompt,
            previous_interaction_id=previous_id,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    save_exchange(
        session_id=session_id,
        client_ip=_client_ip(request),
        prompt=payload.prompt,
        reply=str(result["reply"]),
        model=str(result["model"]),
        interaction_id=str(result["interaction_id"]),
        latency_ms=float(result["latency_ms"]),
        usage=result["usage"],
    )

    return ChatResponse(session_id=session_id, **result)


@app.post("/api/chat/stream")
async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    session_id = payload.session_id or uuid.uuid4().hex[:12]
    previous_id = payload.previous_interaction_id or get_last_interaction_id(session_id)
    client_ip = _client_ip(request)

    async def event_generator() -> AsyncIterator[str]:
        reply_chunks: list[str] = []
        try:
            async for event in stream_prompt(
                prompt=payload.prompt,
                previous_interaction_id=previous_id,
            ):
                if event["type"] == "delta":
                    reply_chunks.append(str(event["text"]))
                elif event["type"] == "done":
                    event["session_id"] = session_id
                    save_exchange(
                        session_id=session_id,
                        client_ip=client_ip,
                        prompt=payload.prompt,
                        reply="".join(reply_chunks),
                        model=str(event["model"]),
                        interaction_id=str(event["interaction_id"]),
                        latency_ms=float(event["latency_ms"]),
                        usage=event["usage"],
                    )
                yield f"data: {json.dumps(event)}\n\n"
        except GeminiServiceError as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': exc.message})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"
if WEB_DIST_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIST_DIR, html=True), name="web")
