import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import type { TokenUsage } from '../api/geminiAPI'
import { MarkdownMessage } from './MarkdownMessage'

export interface ChatTurn {
  id: string
  role: 'user' | 'assistant'
  content: string
  model?: string
  latencyMs?: number
  usage?: TokenUsage | null
  mode?: 'sse' | 'json'
  streaming?: boolean
}

interface ChatPanelProps {
  messages: ChatTurn[]
  isSending: boolean
  mode: 'sse' | 'json'
  error: string | null
  onModeChange: (mode: 'sse' | 'json') => void
  onSend: (prompt: string) => void
  onStop: () => void
  onDismissError: () => void
}

const STARTER_PROMPTS = [
  'Explain how a TLS 1.3 handshake works in 3 concise bullets.',
  'Compare Server-Sent Events (SSE) vs standard REST JSON.',
  'What happens during DNS resolution before an HTTPS request?',
]

export function ChatPanel({
  messages,
  isSending,
  mode,
  error,
  onModeChange,
  onSend,
  onStop,
  onDismissError,
}: ChatPanelProps) {
  const [prompt, setPrompt] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const submitPrompt = () => {
    const trimmed = prompt.trim()
    if (!trimmed || isSending) return
    setPrompt('')
    onSend(trimmed)
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    submitPrompt()
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submitPrompt()
    }
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col bg-white">
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        {messages.length === 0 ? (
          <div className="mx-auto flex h-full max-w-xl flex-col justify-center">
            <h2 className="text-lg font-semibold text-slate-900">
              Ready to relay prompts
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Prompts travel over your LAN to the FastAPI relay, then over HTTPS
              (TLS 1.3) to Google Gemini. Pick a starter question or type your
              own below.
            </p>
            <div className="mt-5 grid gap-2">
              {STARTER_PROMPTS.map((sample) => (
                <button
                  key={sample}
                  type="button"
                  onClick={() => onSend(sample)}
                  disabled={isSending}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-left text-sm text-slate-700 transition hover:border-teal-600 hover:bg-white disabled:opacity-50"
                >
                  {sample}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto flex max-w-3xl flex-col gap-4">
            {messages.map((msg) => (
              <article
                key={msg.id}
                data-testid={`message-${msg.role}`}
                className={
                  msg.role === 'user'
                    ? 'ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-slate-900 px-4 py-3 text-sm leading-relaxed text-white'
                    : 'mr-auto max-w-[90%] rounded-2xl rounded-bl-sm border border-slate-200 bg-slate-50 px-4 py-3 text-sm leading-relaxed text-slate-900'
                }
              >
                {msg.role === 'assistant' ? (
                  msg.content ? (
                    <MarkdownMessage content={msg.content} />
                  ) : msg.streaming ? (
                    <span className="text-slate-400">Waiting for stream...</span>
                  ) : null
                ) : (
                  <div className="whitespace-pre-wrap break-words">
                    {msg.content}
                  </div>
                )}
                {msg.role === 'assistant' && !msg.streaming && (
                  <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-slate-200 pt-2 font-mono text-xs text-slate-500">
                    {msg.mode && <span>{msg.mode.toUpperCase()}</span>}
                    {msg.latencyMs !== undefined && (
                      <span>{msg.latencyMs.toFixed(0)} ms</span>
                    )}
                    {msg.usage?.total_tokens != null && (
                      <span>{msg.usage.total_tokens} tok</span>
                    )}
                    {msg.model && <span>{msg.model}</span>}
                  </div>
                )}
              </article>
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="mx-4 mb-2 flex items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-sm text-red-800 sm:mx-6"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={onDismissError}
            className="text-xs font-medium text-red-700 underline hover:text-red-900"
          >
            Dismiss
          </button>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="border-t border-slate-200 bg-slate-50 px-4 py-3 sm:px-6"
      >
        <div className="mx-auto max-w-3xl">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
            <div
              className="inline-flex rounded-md border border-slate-200 bg-white p-0.5"
              role="group"
              aria-label="Transport mode"
            >
              <button
                type="button"
                onClick={() => onModeChange('sse')}
                className={`rounded px-2.5 py-1 font-medium transition ${
                  mode === 'sse'
                    ? 'bg-teal-700 text-white'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                SSE Stream
              </button>
              <button
                type="button"
                onClick={() => onModeChange('json')}
                className={`rounded px-2.5 py-1 font-medium transition ${
                  mode === 'json'
                    ? 'bg-teal-700 text-white'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                REST JSON
              </button>
            </div>
            <span>Enter to send · Shift+Enter for newline</span>
          </div>

          <div className="flex items-end gap-2">
            <textarea
              aria-label="Prompt"
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask Gemini through your local network relay..."
              disabled={isSending}
              className="flex-1 resize-none rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none disabled:bg-slate-100"
            />
            {isSending && mode === 'sse' ? (
              <button
                type="button"
                onClick={onStop}
                className="h-11 rounded-lg bg-red-600 px-4 text-sm font-medium text-white transition hover:bg-red-700"
              >
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={isSending || !prompt.trim()}
                className="h-11 rounded-lg bg-teal-700 px-5 text-sm font-medium text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {isSending ? 'Sending...' : 'Send'}
              </button>
            )}
          </div>
        </div>
      </form>
    </section>
  )
}
