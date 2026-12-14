from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    model: str
    lan_ip: str
    timestamp: str


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=10000)
    session_id: str | None = None
    previous_interaction_id: str | None = None


class TokenUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class ChatResponse(BaseModel):
    reply: str
    interaction_id: str
    session_id: str
    model: str
    latency_ms: float
    usage: TokenUsage | None = None


class DiagnosticsResponse(BaseModel):
    target_host: str
    target_port: int
    reachable: bool
    resolved_ip: str | None = None
    resolved_ips: list[str] = Field(default_factory=list)
    dns_ms: float | None = None
    tcp_connect_ms: float | None = None
    tls_handshake_ms: float | None = None
    total_ms: float | None = None
    tls_version: str | None = None
    cipher_name: str | None = None
    cipher_bits: int | None = None
    cert_subject: str | None = None
    cert_issuer: str | None = None
    cert_not_after: str | None = None
    error: str | None = None
    timestamp: str


class MessageRecord(BaseModel):
    id: int
    session_id: str
    client_ip: str
    prompt: str
    reply: str
    model: str
    interaction_id: str
    latency_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    created_at: str


class HistoryResponse(BaseModel):
    total_messages: int
    avg_latency_ms: float
    total_tokens: int
    messages: list[MessageRecord]
