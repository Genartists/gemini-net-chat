import { useRef, useState } from 'react'
import useSWR from 'swr'
import {
  ApiError,
  getHealth,
  getHistory,
  sendChat,
  streamChat,
} from './api/geminiAPI'
import type { MessageRecord } from './api/geminiAPI'
import { ChatPanel } from './components/ChatPanel'
import type { ChatTurn } from './components/ChatPanel'
import { DiagnosticsPanel } from './components/DiagnosticsPanel'
import { HistoryPanel } from './components/HistoryPanel'

function createSessionId(): string {
  return `web-${Math.random().toString(36).slice(2, 10)}`
}

export default function App() {
  const [sessionId, setSessionId] = useState(createSessionId)
  const [messages, setMessages] = useState<ChatTurn[]>([])
  const [mode, setMode] = useState<'sse' | 'json'>('sse')
  const [isSending, setIsSending] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [inspectorTab, setInspectorTab] = useState<'diagnostics' | 'history'>(
    'diagnostics',
  )
  const [filterSession, setFilterSession] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  const { data: health, error: healthError } = useSWR('health', getHealth, {
    refreshInterval: 30000,
    shouldRetryOnError: false,
  })

  const {
    data: history,
    error: historyError,
    isLoading: historyLoading,
    mutate: refreshHistory,
  } = useSWR(
    ['history', filterSession ? sessionId : 'all'],
    ([, scope]) =>
      getHistory(scope === 'all' ? { limit: 30 } : { sessionId: scope, limit: 30 }),
    { shouldRetryOnError: false },
  )

  const handleNewSession = () => {
    abortRef.current?.abort()
    setSessionId(createSessionId())
    setMessages([])
    setChatError(null)
    setIsSending(false)
  }

  const handleResumeSession = (record: MessageRecord) => {
    abortRef.current?.abort()
    setSessionId(record.session_id)
    setChatError(null)
    const sessionMessages = (history?.messages ?? [])
      .filter((m) => m.session_id === record.session_id)
      .reverse()
      .flatMap<ChatTurn>((m) => [
        { id: `u-${m.id}`, role: 'user', content: m.prompt },
        {
          id: `a-${m.id}`,
          role: 'assistant',
          content: m.reply,
          model: m.model,
          latencyMs: m.latency_ms,
          usage: {
            input_tokens: m.input_tokens,
            output_tokens: m.output_tokens,
            total_tokens: m.total_tokens,
          },
        },
      ])
    setMessages(sessionMessages)
  }

  const handleStop = () => {
    abortRef.current?.abort()
  }

  const handleSend = async (prompt: string) => {
    setChatError(null)
    setIsSending(true)

    const userTurn: ChatTurn = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: prompt,
    }
    const assistantId = `a-${Date.now() + 1}`

    setMessages((prev) => [
      ...prev,
      userTurn,
      {
        id: assistantId,
        role: 'assistant',
        content: '',
        mode,
        streaming: true,
      },
    ])

    try {
      if (mode === 'json') {
        const res = await sendChat({ prompt, session_id: sessionId })
        setSessionId(res.session_id)
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: res.reply,
                  model: res.model,
                  latencyMs: res.latency_ms,
                  usage: res.usage,
                  streaming: false,
                }
              : m,
          ),
        )
      } else {
        const controller = new AbortController()
        abortRef.current = controller
        let streamFailed = false

        await streamChat(
          { prompt, session_id: sessionId },
          {
            onDelta: (chunk) => {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + chunk }
                    : m,
                ),
              )
            },
            onDone: (event) => {
              setSessionId(event.session_id)
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        model: event.model,
                        latencyMs: event.latency_ms,
                        usage: event.usage,
                        streaming: false,
                      }
                    : m,
                ),
              )
            },
            onError: (msg) => {
              streamFailed = true
              setChatError(msg)
            },
          },
          controller.signal,
        )

        if (streamFailed) {
          setMessages((prev) => prev.filter((m) => m.id !== assistantId))
        }
      }

      void refreshHistory()
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, streaming: false } : m,
          ),
        )
      } else {
        const message =
          err instanceof ApiError
            ? `HTTP ${err.status}: ${err.message}`
            : err instanceof Error
              ? err.message
              : 'Request failed'
        setChatError(message)
        setMessages((prev) => prev.filter((m) => m.id !== assistantId))
      }
    } finally {
      abortRef.current = null
      setIsSending(false)
    }
  }

  return (
    <div className="flex h-full flex-col bg-slate-50 text-slate-900">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 font-mono text-xs font-bold text-white">
            GN
          </div>
          <div>
            <h1 className="text-sm font-semibold leading-tight text-slate-900">
              gemini-net-chat
            </h1>
            <p className="text-xs text-slate-500">
              3-Tier Networked AI Relay · CPAN-226
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div
            data-testid="relay-status"
            className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 font-mono text-xs text-slate-700"
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health
                  ? 'bg-emerald-600'
                  : healthError
                    ? 'bg-red-500'
                    : 'bg-amber-400'
              }`}
            />
            {health ? (
              <span>
                {health.lan_ip} · {health.model}
              </span>
            ) : healthError ? (
              <span>Relay offline</span>
            ) : (
              <span>Connecting...</span>
            )}
          </div>

          <span className="hidden rounded-md bg-slate-100 px-2 py-1 font-mono text-xs text-slate-600 sm:inline">
            {sessionId}
          </span>

          <button
            type="button"
            onClick={handleNewSession}
            className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
          >
            New Session
          </button>
        </div>
      </header>

      <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <ChatPanel
          messages={messages}
          isSending={isSending}
          mode={mode}
          error={chatError}
          onModeChange={setMode}
          onSend={handleSend}
          onStop={handleStop}
          onDismissError={() => setChatError(null)}
        />

        <aside className="flex w-full flex-col border-t border-slate-200 bg-slate-50 lg:w-96 lg:border-l lg:border-t-0">
          <div className="flex border-b border-slate-200 bg-white px-3 pt-2">
            <button
              type="button"
              onClick={() => setInspectorTab('diagnostics')}
              className={`border-b-2 px-3 pb-2 text-xs font-medium transition ${
                inspectorTab === 'diagnostics'
                  ? 'border-teal-700 text-teal-800'
                  : 'border-transparent text-slate-500 hover:text-slate-900'
              }`}
            >
              Diagnostics
            </button>
            <button
              type="button"
              onClick={() => setInspectorTab('history')}
              className={`border-b-2 px-3 pb-2 text-xs font-medium transition ${
                inspectorTab === 'history'
                  ? 'border-teal-700 text-teal-800'
                  : 'border-transparent text-slate-500 hover:text-slate-900'
              }`}
            >
              History ({history?.total_messages ?? 0})
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            {inspectorTab === 'diagnostics' ? (
              <DiagnosticsPanel />
            ) : (
              <HistoryPanel
                history={history}
                isLoading={historyLoading}
                error={
                  historyError instanceof Error ? historyError.message : null
                }
                filterSession={filterSession}
                currentSessionId={sessionId}
                onToggleFilter={setFilterSession}
                onRefresh={() => void refreshHistory()}
                onSelectSession={handleResumeSession}
              />
            )}
          </div>
        </aside>
      </main>
    </div>
  )
}
