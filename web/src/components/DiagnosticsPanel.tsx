import { useState } from 'react'
import { ApiError, getDiagnostics } from '../api/geminiAPI'
import type { DiagnosticsResponse } from '../api/geminiAPI'

function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-2 border-b border-slate-100 py-1.5 text-xs">
      <span className="text-slate-500">{label}</span>
      <span className="text-right font-mono font-medium text-slate-900">
        {value}
      </span>
    </div>
  )
}

export function DiagnosticsPanel() {
  const [data, setData] = useState<DiagnosticsResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const runProbe = async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await getDiagnostics()
      setData(result)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Diagnostics failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Upstream Probe
          </h2>
          <p className="text-xs text-slate-500">
            DNS, TCP handshake, and TLS inspection
          </p>
        </div>
        <button
          type="button"
          onClick={runProbe}
          disabled={loading}
          className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-800 disabled:bg-slate-400"
        >
          {loading ? 'Probing...' : 'Run Probe'}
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

      {!data && !error && (
        <p className="rounded-lg border border-dashed border-slate-200 bg-white p-4 text-xs text-slate-500">
          Run a live probe to inspect DNS resolution, TCP 3-way handshake
          latency, TLS version, cipher suite, and Google certificate details on
          port 443.
        </p>
      )}

      {data && (
        <div
          data-testid="diagnostics-result"
          className="rounded-lg border border-slate-200 bg-white p-3.5"
        >
          <div className="mb-3 flex items-center justify-between">
            <span className="font-mono text-xs text-slate-700">
              {data.target_host}:{data.target_port}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                data.reachable
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-red-50 text-red-700'
              }`}
            >
              {data.reachable ? 'Reachable' : 'Unreachable'}
            </span>
          </div>

          {data.error && (
            <p className="mb-3 rounded bg-red-50 p-2 font-mono text-xs text-red-700">
              {data.error}
            </p>
          )}

          <div className="mb-3 grid grid-cols-3 gap-2">
            <div className="rounded-md bg-slate-50 p-2 text-center">
              <div className="text-[11px] text-slate-500">DNS</div>
              <div className="font-mono text-xs font-semibold text-slate-900">
                {data.dns_ms != null ? `${data.dns_ms} ms` : '—'}
              </div>
            </div>
            <div className="rounded-md bg-slate-50 p-2 text-center">
              <div className="text-[11px] text-slate-500">TCP</div>
              <div className="font-mono text-xs font-semibold text-slate-900">
                {data.tcp_connect_ms != null ? `${data.tcp_connect_ms} ms` : '—'}
              </div>
            </div>
            <div className="rounded-md bg-slate-50 p-2 text-center">
              <div className="text-[11px] text-slate-500">TLS</div>
              <div className="font-mono text-xs font-semibold text-slate-900">
                {data.tls_handshake_ms != null
                  ? `${data.tls_handshake_ms} ms`
                  : '—'}
              </div>
            </div>
          </div>

          <div>
            <MetricRow label="Resolved IP" value={data.resolved_ip ?? '—'} />
            <MetricRow
              label="Total Probe"
              value={data.total_ms != null ? `${data.total_ms} ms` : '—'}
            />
            <MetricRow label="TLS Version" value={data.tls_version ?? '—'} />
            <MetricRow
              label="Cipher"
              value={
                data.cipher_name
                  ? `${data.cipher_name} (${data.cipher_bits ?? '?'}b)`
                  : '—'
              }
            />
            <MetricRow label="Cert Issuer" value={data.cert_issuer ?? '—'} />
            <MetricRow
              label="Cert Expires"
              value={data.cert_not_after ?? '—'}
            />
          </div>
        </div>
      )}
    </div>
  )
}
