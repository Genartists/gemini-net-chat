import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const MOCK_HEALTH = {
  status: 'ok',
  model: 'gemini-4-hydrogen',
  lan_ip: '192.168.1.133',
  timestamp: '2026-12-13T22:00:00+00:00',
}

const MOCK_DIAGNOSTICS = {
  target_host: 'generativelanguage.googleapis.com',
  target_port: 443,
  reachable: true,
  resolved_ip: '172.217.117.4',
  resolved_ips: ['172.217.117.4'],
  dns_ms: 19.4,
  tcp_connect_ms: 14.2,
  tls_handshake_ms: 38.7,
  total_ms: 72.3,
  tls_version: 'TLSv1.3',
  cipher_name: 'TLS_AES_256_GCM_SHA384',
  cipher_bits: 256,
  cert_subject: 'upload.video.google.com',
  cert_issuer: 'Google Trust Services',
  cert_not_after: 'Feb 22 08:36:11 2027 GMT',
  error: null,
  timestamp: '2026-12-13T22:00:00+00:00',
}

const EMPTY_HISTORY = {
  total_messages: 0,
  avg_latency_ms: 0,
  total_tokens: 0,
  messages: [],
}

async function mockBaseApis(page: Page) {
  await page.route('**/api/health', (route) =>
    route.fulfill({ json: MOCK_HEALTH }),
  )
  await page.route('**/api/history*', (route) =>
    route.fulfill({ json: EMPTY_HISTORY }),
  )
}

test('shows relay online status with LAN IP and model', async ({ page }) => {
  await mockBaseApis(page)
  await page.goto('/')

  await expect(page.getByTestId('relay-status')).toContainText(
    '192.168.1.133 · gemini-4-hydrogen',
  )
})

test('streams SSE chat reply and shows telemetry footer', async ({ page }) => {
  let historyCalls = 0
  await page.route('**/api/health', (route) =>
    route.fulfill({ json: MOCK_HEALTH }),
  )
  await page.route('**/api/history*', (route) => {
    historyCalls += 1
    if (historyCalls === 1) {
      return route.fulfill({ json: EMPTY_HISTORY })
    }
    return route.fulfill({
      json: {
        total_messages: 1,
        avg_latency_ms: 215,
        total_tokens: 42,
        messages: [
          {
            id: 1,
            session_id: 'web-stream-1',
            client_ip: '192.168.1.44',
            prompt: 'Hello Gemini',
            reply: 'Hello from SSE stream!',
            model: 'gemini-4-hydrogen',
            interaction_id: 'int_sse_1',
            latency_ms: 215,
            input_tokens: 12,
            output_tokens: 30,
            total_tokens: 42,
            created_at: '2026-12-13T22:00:01+00:00',
          },
        ],
      },
    })
  })
  await page.route('**/api/chat/stream', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: [
        'data: {"type":"delta","text":"Hello from "}\n\n',
        'data: {"type":"delta","text":"SSE stream!"}\n\n',
        'data: {"type":"done","interaction_id":"int_sse_1","session_id":"web-stream-1","model":"gemini-4-hydrogen","latency_ms":215,"usage":{"input_tokens":12,"output_tokens":30,"total_tokens":42}}\n\n',
      ].join(''),
    }),
  )

  await page.goto('/')
  await page.getByLabel('Prompt').fill('Hello Gemini')
  await page.getByRole('button', { name: 'Send' }).click()

  await expect(page.getByTestId('message-user')).toContainText('Hello Gemini')
  const reply = page.getByTestId('message-assistant')
  await expect(reply).toContainText('Hello from SSE stream!')
  await expect(reply).toContainText('SSE')
  await expect(reply).toContainText('215 ms')
  await expect(reply).toContainText('42 tok')
  await expect(page.getByRole('button', { name: 'History (1)' })).toBeVisible()
})

test('sends prompt in REST JSON mode when toggled', async ({ page }) => {
  await mockBaseApis(page)
  await page.route('**/api/chat', (route) =>
    route.fulfill({
      json: {
        reply: 'PONG via JSON',
        interaction_id: 'int_json_1',
        session_id: 'web-json-1',
        model: 'gemini-4-hydrogen',
        latency_ms: 148,
        usage: { input_tokens: 8, output_tokens: 4, total_tokens: 12 },
      },
    }),
  )

  await page.goto('/')
  await page.getByRole('button', { name: 'REST JSON', exact: true }).click()
  await page.getByLabel('Prompt').fill('Ping')
  await page.getByRole('button', { name: 'Send' }).click()

  const reply = page.getByTestId('message-assistant')
  await expect(reply).toContainText('PONG via JSON')
  await expect(reply).toContainText('JSON')
  await expect(reply).toContainText('148 ms')
})

test('displays and dismisses error alert on 503 failure', async ({ page }) => {
  await mockBaseApis(page)
  await page.route('**/api/chat/stream', (route) =>
    route.fulfill({
      status: 503,
      json: { detail: 'Unable to reach Gemini API' },
    }),
  )

  await page.goto('/')
  await page.getByLabel('Prompt').fill('Offline test')
  await page.getByRole('button', { name: 'Send' }).click()

  const alert = page.getByRole('alert')
  await expect(alert).toContainText('HTTP 503: Unable to reach Gemini API')
  await page.getByRole('button', { name: 'Dismiss' }).click()
  await expect(alert).toBeHidden()
})

test('runs network diagnostics probe and renders DNS/TCP/TLS metrics', async ({
  page,
}) => {
  await mockBaseApis(page)
  await page.route('**/api/diagnostics', (route) =>
    route.fulfill({ json: MOCK_DIAGNOSTICS }),
  )

  await page.goto('/')
  await page.getByRole('button', { name: 'Run Probe' }).click()

  const panel = page.getByTestId('diagnostics-result')
  await expect(panel).toContainText('Reachable')
  await expect(panel).toContainText('172.217.117.4')
  await expect(panel).toContainText('19.4 ms')
  await expect(panel).toContainText('14.2 ms')
  await expect(panel).toContainText('38.7 ms')
  await expect(panel).toContainText('TLSv1.3')
  await expect(panel).toContainText('TLS_AES_256_GCM_SHA384')
  await expect(panel).toContainText('Google Trust Services')
})

test('displays SQLite history telemetry and resumes a past session', async ({
  page,
}) => {
  await page.route('**/api/health', (route) =>
    route.fulfill({ json: MOCK_HEALTH }),
  )
  await page.route('**/api/history*', (route) =>
    route.fulfill({
      json: {
        total_messages: 1,
        avg_latency_ms: 185,
        total_tokens: 64,
        messages: [
          {
            id: 7,
            session_id: 'lan-laptop-2',
            client_ip: '192.168.1.88',
            prompt: 'What is TCP?',
            reply: 'TCP is a reliable connection-oriented transport protocol.',
            model: 'gemini-4-hydrogen',
            interaction_id: 'int_hist_7',
            latency_ms: 185,
            input_tokens: 20,
            output_tokens: 44,
            total_tokens: 64,
            created_at: '2026-12-13T21:55:00+00:00',
          },
        ],
      },
    }),
  )

  await page.goto('/')
  await page.getByRole('button', { name: 'History (1)' }).click()

  const item = page.getByTestId('history-item')
  await expect(item).toContainText('192.168.1.88')
  await expect(item).toContainText('What is TCP?')
  await page.getByRole('button', { name: 'Resume' }).click()

  await expect(page.getByTestId('message-user')).toContainText('What is TCP?')
  await expect(page.getByTestId('message-assistant')).toContainText(
    'TCP is a reliable connection-oriented transport protocol.',
  )
})

test('formats markdown bold, inline code, and bullet lists in bot replies', async ({
  page,
}) => {
  await mockBaseApis(page)
  await page.route('**/api/chat/stream', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: [
        'data: {"type":"delta","text":"### Montreal Tips\\n* Visit **Old Montreal**\\n* Try `TLSv1.3` over port 443\\n"}\n\n',
        'data: {"type":"done","interaction_id":"int_md_1","session_id":"web-md-1","model":"gemini-4-hydrogen","latency_ms":120,"usage":{"input_tokens":5,"output_tokens":15,"total_tokens":20}}\n\n',
      ].join(''),
    }),
  )

  await page.goto('/')
  await page.getByLabel('Prompt').fill('Give me tips')
  await page.getByRole('button', { name: 'Send' }).click()

  const reply = page.getByTestId('message-assistant')
  await expect(reply.locator('strong')).toHaveText('Old Montreal')
  await expect(reply.locator('code')).toHaveText('TLSv1.3')
  await expect(reply.locator('li')).toHaveCount(2)
  await expect(reply).not.toContainText('**')
})
