import axios from 'axios'

export interface HealthResponse {
  status: string
  model: string
  lan_ip: string
  timestamp: string
}

export interface ChatRequest {
  prompt: string
  session_id?: string | null
  previous_interaction_id?: string | null
}

export interface TokenUsage {
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
}

export interface ChatResponse {
  reply: string
  interaction_id: string
  session_id: string
  model: string
  latency_ms: number
  usage: TokenUsage | null
}

export interface DiagnosticsResponse {
  target_host: string
  target_port: number
  reachable: boolean
  resolved_ip: string | null
  resolved_ips: string[]
  dns_ms: number | null
  tcp_connect_ms: number | null
  tls_handshake_ms: number | null
  total_ms: number | null
  tls_version: string | null
  cipher_name: string | null
  cipher_bits: number | null
  cert_subject: string | null
  cert_issuer: string | null
  cert_not_after: string | null
  error: string | null
  timestamp: string
}

export interface MessageRecord {
  id: number
  session_id: string
  client_ip: string
  prompt: string
  reply: string
  model: string
  interaction_id: string
  latency_ms: number
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  created_at: string
}

export interface HistoryResponse {
  total_messages: number
  avg_latency_ms: number
  total_tokens: number
  messages: MessageRecord[]
}

export type StreamDeltaEvent = {
  type: 'delta'
  text: string
}

export type StreamDoneEvent = {
  type: 'done'
  interaction_id: string
  session_id: string
  model: string
  latency_ms: number
  usage: TokenUsage | null
}

export type StreamErrorEvent = {
  type: 'error'
  message: string
}

export type StreamEvent = StreamDeltaEvent | StreamDoneEvent | StreamErrorEvent

export interface StreamCallbacks {
  onDelta: (text: string) => void
  onDone?: (event: StreamDoneEvent) => void
  onError?: (message: string) => void
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

const API_BASE_URL =
  (import.meta.env?.VITE_API_BASE_URL as string | undefined) ?? ''

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
})

function extractErrorMessage(data: unknown, fallback: string): string {
  if (typeof data === 'object' && data !== null && 'detail' in data) {
    const detail = (data as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0]
      if (typeof first === 'object' && first !== null && 'msg' in first) {
        return String((first as { msg: unknown }).msg)
      }
    }
  }
  return fallback
}

function toApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err
  if (axios.isAxiosError(err)) {
    const status = err.response?.status ?? 0
    const message = extractErrorMessage(err.response?.data, err.message)
    return new ApiError(status, message)
  }
  return new ApiError(0, err instanceof Error ? err.message : 'Unknown error')
}

export function parseSSEBuffer(buffer: string): {
  events: StreamEvent[]
  remainder: string
} {
  const normalized = buffer.replace(/\r\n/g, '\n')
  const frames = normalized.split('\n\n')
  const remainder = frames.pop() ?? ''
  const events: StreamEvent[] = []

  for (const frame of frames) {
    for (const line of frame.split('\n')) {
      if (line.startsWith('data: ')) {
        events.push(JSON.parse(line.slice(6)) as StreamEvent)
      }
    }
  }

  return { events, remainder }
}

export async function getHealth(): Promise<HealthResponse> {
  try {
    const { data } = await apiClient.get<HealthResponse>('/api/health')
    return data
  } catch (err) {
    throw toApiError(err)
  }
}

export async function getDiagnostics(): Promise<DiagnosticsResponse> {
  try {
    const { data } = await apiClient.get<DiagnosticsResponse>('/api/diagnostics')
    return data
  } catch (err) {
    throw toApiError(err)
  }
}

export async function getHistory(options?: {
  sessionId?: string
  limit?: number
}): Promise<HistoryResponse> {
  try {
    const { data } = await apiClient.get<HistoryResponse>('/api/history', {
      params: {
        session_id: options?.sessionId,
        limit: options?.limit,
      },
    })
    return data
  } catch (err) {
    throw toApiError(err)
  }
}

export async function sendChat(payload: ChatRequest): Promise<ChatResponse> {
  try {
    const { data } = await apiClient.post<ChatResponse>('/api/chat', payload)
    return data
  } catch (err) {
    throw toApiError(err)
  }
}

export async function streamChat(
  payload: ChatRequest,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const baseUrl = apiClient.defaults.baseURL ?? ''
  const response = await fetch(`${baseUrl}/api/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })

  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      extractErrorMessage(body, `Request failed with status ${response.status}`),
    )
  }

  if (!response.body) {
    throw new ApiError(0, 'Response body is not readable')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const dispatch = (events: StreamEvent[]) => {
    for (const event of events) {
      if (event.type === 'delta') {
        callbacks.onDelta(event.text)
      } else if (event.type === 'done') {
        callbacks.onDone?.(event)
      } else if (event.type === 'error') {
        callbacks.onError?.(event.message)
      }
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const parsed = parseSSEBuffer(buffer)
      buffer = parsed.remainder
      dispatch(parsed.events)
    }

    buffer += decoder.decode()
    if (buffer.trim()) {
      const parsed = parseSSEBuffer(`${buffer}\n\n`)
      dispatch(parsed.events)
    }
  } finally {
    reader.releaseLock()
  }
}
