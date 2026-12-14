import type { HistoryResponse, MessageRecord } from '../api/geminiAPI'

function stripMarkdown(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^\s*[-*]\s+/gm, '')
    .replace(/\s+/g, ' ')
    .trim()
}

interface HistoryPanelProps {
  history: HistoryResponse | undefined
  isLoading: boolean
  error: string | null
  filterSession: boolean
  currentSessionId: string
  onToggleFilter: (onlyCurrent: boolean) => void
  onRefresh: () => void
  onSelectSession: (record: MessageRecord) => void
}

export function HistoryPanel({
  history,
  isLoading,
  error,
  filterSession,
  currentSessionId,
  onToggleFilter,
  onRefresh,
  onSelectSession,
}: HistoryPanelProps) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            SQLite Telemetry
          </h2>
          <p className="text-xs text-slate-500">
            Saved exchanges &amp; client IPs
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={isLoading}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          Refresh
        </button>
      </div>

      <div className="inline-flex rounded-md border border-slate-200 bg-white p-0.5 text-xs">
        <button
          type="button"
          onClick={() => onToggleFilter(false)}
          className={`flex-1 rounded py-1 font-medium ${
            !filterSession
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          All Sessions
        </button>
        <button
          type="button"
          onClick={() => onToggleFilter(true)}
          className={`flex-1 rounded py-1 font-medium ${
            filterSession
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          This Session
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 p-2.5 text-xs text-red-700"
        >
          {error}
        </div>
      )}

      {history && (
        <>
          <div className="grid grid-cols-3 gap-2">
            <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-center">
              <div className="text-[11px] text-slate-500">Messages</div>
              <div className="font-mono text-sm font-semibold text-slate-900">
                {history.total_messages}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-center">
              <div className="text-[11px] text-slate-500">Avg RTT</div>
              <div className="font-mono text-sm font-semibold text-slate-900">
                {history.avg_latency_ms.toFixed(0)} ms
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-center">
              <div className="text-[11px] text-slate-500">Tokens</div>
              <div className="font-mono text-sm font-semibold text-slate-900">
                {history.total_tokens}
              </div>
            </div>
          </div>

          {history.messages.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-200 bg-white p-4 text-xs text-slate-500">
              No saved messages yet. Send a prompt to log it to SQLite.
            </p>
          ) : (
            <ul className="flex flex-col gap-2">
              {history.messages.map((item) => (
                <li
                  key={item.id}
                  data-testid="history-item"
                  className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2 font-mono text-[11px] text-slate-500">
                    <span>{item.client_ip}</span>
                    <span>{item.latency_ms.toFixed(0)} ms</span>
                  </div>
                  <p className="mt-1 line-clamp-2 font-medium text-slate-900">
                    {item.prompt}
                  </p>
                  <p className="mt-0.5 line-clamp-2 text-slate-600">
                    {stripMarkdown(item.reply)}
                  </p>
                  <div className="mt-2 flex items-center justify-between border-t border-slate-100 pt-1.5 font-mono text-[11px] text-slate-500">
                    <span>
                      {item.session_id}
                      {item.session_id === currentSessionId ? ' (active)' : ''}
                    </span>
                    {item.session_id !== currentSessionId && (
                      <button
                        type="button"
                        onClick={() => onSelectSession(item)}
                        className="font-sans font-medium text-teal-700 hover:underline"
                      >
                        Resume
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  )
}
