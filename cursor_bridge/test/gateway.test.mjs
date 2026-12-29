import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { describe, it } from 'node:test'
import { fileURLToPath } from 'node:url'
import { sessionKeyFor } from '../dist-node/gateway/backend.js'
import { loadConfig } from '../dist-node/gateway/config.js'
import { GatewayError } from '../dist-node/gateway/errors.js'
import { createGatewayServer } from '../dist-node/gateway/http-server.js'
import { Logger } from '../dist-node/gateway/log.js'
import { MockBackend, mockContent, mockUsage } from '../dist-node/gateway/mock-backend.js'
import { maskKey, redact } from '../dist-node/shared/redact.js'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const TEST_TOKEN = 'a'.repeat(64)

async function startGateway(overrides = {}) {
  const logger = new Logger({ minLevel: 'error' })
  const backend = new MockBackend({
    logger,
    chunkDelayMs: overrides.chunkDelayMs ?? 0,
    timeoutMs: overrides.timeoutMs ?? 150,
    forceToolCalls: overrides.forceToolCalls ?? false,
  })
  const server = createGatewayServer({
    backend: overrides.backend ?? backend,
    defaultModel: overrides.defaultModel ?? 'cursor-composer-2',
    version: '0.0.0-test',
    host: '127.0.0.1',
    apiToken: overrides.apiToken ?? null,
    controlToken: overrides.controlToken ?? null,
    // S1: the product always sets a token; these harnesses keep the old
    // anonymous behaviour unless a test asks for the strict path.
    allowAnonymous: overrides.allowAnonymous ?? true,
    apiKeyPresent: true,
    logger,
    ...(overrides.maxConcurrentRuns !== undefined
      ? { maxConcurrentRuns: overrides.maxConcurrentRuns }
      : {}),
  })
  const { port } = await server.listen(0)
  return { server, backend, port, base: `http://127.0.0.1:${port}` }
}

async function withGateway(overrides, fn) {
  const gateway = await startGateway(overrides)
  try {
    await fn(gateway)
  } finally {
    await gateway.server.close()
  }
}

async function getJson(url, init) {
  const response = await fetch(url, init)
  const text = await response.text()
  return {
    status: response.status,
    headers: response.headers,
    body: text ? JSON.parse(text) : null,
  }
}

async function postJson(url, payload, init = {}) {
  return getJson(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(init.headers ?? {}) },
    body: JSON.stringify(payload),
    ...init,
  })
}

function parseSse(text) {
  return text
    .split('\n')
    .filter((line) => line.startsWith('data: '))
    .map((line) => line.slice(6).trim())
    .map((data) => (data === '[DONE]' ? { done: true } : JSON.parse(data)))
}

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

describe('gateway contract (mock mode)', () => {
  it('health reports mode, port and live stats', async () => {
    await withGateway({}, async ({ base, port }) => {
      const { status, body } = await getJson(`${base}/health`)
      assert.equal(status, 200)
      assert.equal(body.status, 'ok')
      assert.equal(body.mode, 'mock')
      assert.equal(body.port, port)
      assert.equal(body.host, '127.0.0.1')
      assert.equal(body.defaultModel, 'cursor-composer-2')
      assert.equal(typeof body.uptimeSec, 'number')
      assert.equal(body.stats.requests, 0)
      assert.equal(body.stats.errors, 0)
      assert.ok(body.stats.peakActiveRuns >= 0)

      const alias = await getJson(`${base}/healthz`)
      assert.equal(alias.status, 200)
      assert.equal(alias.body.mode, 'mock')
    })
  })

  it('serves an OpenAI shaped model list', async () => {
    await withGateway({}, async ({ base }) => {
      const { status, body } = await getJson(`${base}/v1/models`)
      assert.equal(status, 200)
      assert.equal(body.object, 'list')
      assert.ok(Array.isArray(body.data))
      assert.ok(body.data.length >= 2)
      for (const model of body.data) {
        assert.equal(typeof model.id, 'string')
        assert.equal(model.object, 'model')
        assert.equal(model.owned_by, 'cursor')
      }

      const first = body.data[0].id
      const single = await getJson(`${base}/v1/models/${encodeURIComponent(first)}`)
      assert.equal(single.status, 200)
      assert.equal(single.body.id, first)

      const missing = await getJson(`${base}/v1/models/does-not-exist`)
      assert.equal(missing.status, 404)
      assert.equal(missing.body.error.code, 'NOT_FOUND')

      // DSH posts here when the API address has no /v1 suffix.
      const unprefixed = await getJson(`${base}/models`)
      assert.equal(unprefixed.status, 200)
      assert.equal(unprefixed.body.data[0].id, first)
    })
  })

  it('non-stream completion follows the documented formula', async () => {
    await withGateway({}, async ({ base }) => {
      const messages = [{ role: 'user', content: 'hello mock' }]
      const { status, body } = await postJson(`${base}/v1/chat/completions`, {
        model: 'cursor-composer-2',
        messages,
      })
      const unprefixed = await postJson(`${base}/chat/completions`, {
        model: 'cursor-composer-2',
        messages,
      })
      assert.equal(unprefixed.status, 200)
      assert.equal(unprefixed.body.choices[0].message.content, mockContent(messages))
      assert.equal(status, 200)
      assert.equal(body.object, 'chat.completion')
      assert.equal(body.model, 'cursor-composer-2')
      assert.equal(body.choices[0].message.role, 'assistant')
      assert.equal(body.choices[0].finish_reason, 'stop')
      assert.equal(body.choices[0].message.content, mockContent(messages))
      assert.match(body.choices[0].message.content, /^MOCKuser:[0-9a-f]{8}$/)

      const expectedUsage = mockUsage(messages, body.choices[0].message.content)
      assert.deepEqual(body.usage, {
        prompt_tokens: expectedUsage.inputTokens,
        completion_tokens: expectedUsage.outputTokens,
        total_tokens: expectedUsage.inputTokens + expectedUsage.outputTokens,
      })
      assert.equal(body.usage.prompt_tokens, Math.ceil('hello mock'.length / 4))
    })
  })

  it('falls back to the default model and rejects unknown models', async () => {
    await withGateway({ defaultModel: 'cursor-auto' }, async ({ base }) => {
      const fallback = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'no model given' }],
      })
      assert.equal(fallback.status, 200)
      assert.equal(fallback.body.model, 'cursor-auto')

      const unknown = await postJson(`${base}/v1/chat/completions`, {
        model: 'gpt-nope',
        messages: [{ role: 'user', content: 'unknown model' }],
      })
      assert.equal(unknown.status, 404)
      assert.equal(unknown.body.error.code, 'MODEL_NOT_FOUND')
      assert.equal(unknown.body.error.param, 'model')
    })
  })

  it('streams SSE chunks, finish reason, usage and [DONE]', async () => {
    await withGateway({}, async ({ base }) => {
      const messages = [{ role: 'user', content: 'stream please' }]
      const response = await fetch(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          model: 'cursor-composer-2',
          messages,
          stream: true,
          stream_options: { include_usage: true },
        }),
      })
      assert.equal(response.status, 200)
      assert.match(response.headers.get('content-type') ?? '', /text\/event-stream/)
      const text = await response.text()
      const events = parseSse(text)

      assert.ok(events.some((event) => event.done), 'missing [DONE]')
      const chunks = events.filter((event) => !event.done)
      assert.ok(chunks.length >= 4, `expected >=4 chunks, got ${chunks.length}`)
      assert.equal(chunks[0].object, 'chat.completion.chunk')
      assert.equal(chunks[0].choices[0].delta.role, 'assistant')
      const ids = new Set(chunks.map((chunk) => chunk.id))
      assert.equal(ids.size, 1, 'chunk ids must stay constant')

      const content = chunks
        .map((chunk) => chunk.choices?.[0]?.delta?.content ?? '')
        .join('')
      assert.equal(content, mockContent(messages))
      assert.ok(
        chunks.some((chunk) => chunk.choices?.[0]?.finish_reason === 'stop'),
        'missing finish_reason stop',
      )
      const usageChunk = chunks.find((chunk) => chunk.usage)
      assert.ok(usageChunk, 'missing usage chunk')
      assert.equal(usageChunk.usage.total_tokens, usageChunk.usage.prompt_tokens + usageChunk.usage.completion_tokens)
      assert.ok(usageChunk.usage.total_tokens > 0)
    })
  })

  it('validates message shape', async () => {
    await withGateway({}, async ({ base }) => {
      const empty = await postJson(`${base}/v1/chat/completions`, { messages: [] })
      assert.equal(empty.status, 400)
      assert.equal(empty.body.error.code, 'INVALID_REQUEST')

      const badRole = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'robot', content: 'hi' }],
      })
      assert.equal(badRole.status, 400)

      const endsWithAssistant = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'assistant', content: 'hi' }],
      })
      assert.equal(endsWithAssistant.status, 400)

      const badJson = await getJson(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{not json',
      })
      assert.equal(badJson.status, 400)
      assert.equal(badJson.body.error.code, 'INVALID_REQUEST')
    })
  })

  it('maps rate limits and server failures to OpenAI errors', async () => {
    await withGateway({}, async ({ base }) => {
      const limited = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'please TRIGGER_429 now' }],
      })
      assert.equal(limited.status, 429)
      assert.equal(limited.body.error.code, 'RATE_LIMIT')
      assert.equal(limited.body.error.type, 'rate_limit_error')
      assert.equal(limited.headers.get('retry-after'), '1')

      const broken = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'please TRIGGER_500 now' }],
      })
      assert.equal(broken.status, 500)
      assert.equal(broken.body.error.code, 'SERVER')

      const unauthorised = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'please TRIGGER_401 now' }],
      })
      assert.equal(unauthorised.status, 401)
      assert.equal(unauthorised.body.error.code, 'AUTH')
    })
  })

  it('streams one chunk then reports TIMEOUT for TRIGGER_TIMEOUT', async () => {
    await withGateway({ timeoutMs: 120 }, async ({ base }) => {
      const response = await fetch(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: [{ role: 'user', content: 'TRIGGER_TIMEOUT' }],
          stream: true,
        }),
      })
      assert.equal(response.status, 200)
      const text = await response.text()
      assert.match(text, /MOCK-timeout:/)
      assert.match(text, /"code":"TIMEOUT"/)
    })
  })

  it('rejects unsupported endpoints and features with 501', async () => {
    await withGateway({}, async ({ base }) => {
      const embeddings = await postJson(`${base}/v1/embeddings`, { input: 'hi' })
      assert.equal(embeddings.status, 501)
      assert.equal(embeddings.body.error.code, 'NOT_SUPPORTED')
      assert.match(embeddings.body.error.message, /embeddings/i)

      const responses = await postJson(`${base}/v1/responses`, {})
      assert.equal(responses.status, 501)

      const forcedTool = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'hi' }],
        tools: [{ type: 'function', function: { name: 'echo', parameters: { type: 'object' } } }],
        tool_choice: { type: 'function', function: { name: 'echo' } },
      })
      assert.equal(forcedTool.status, 501)
      assert.equal(forcedTool.body.error.code, 'NOT_SUPPORTED')

      const multiChoice = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'hi' }],
        n: 2,
      })
      assert.equal(multiChoice.status, 501)

      const missing = await getJson(`${base}/v1/nope`)
      assert.equal(missing.status, 404)
      assert.equal(missing.body.error.code, 'NOT_FOUND')
    })
  })

  it('answers CORS preflight for local origins only (S1)', async () => {
    await withGateway({}, async ({ base }) => {
      const anonymous = await fetch(`${base}/v1/chat/completions`, { method: 'OPTIONS' })
      assert.equal(anonymous.status, 204)
      assert.equal(anonymous.headers.get('access-control-allow-origin'), null)

      const local = await fetch(`${base}/v1/chat/completions`, {
        method: 'OPTIONS',
        headers: { Origin: 'http://localhost:5173' },
      })
      assert.equal(local.status, 204)
      assert.equal(local.headers.get('access-control-allow-origin'), 'http://localhost:5173')
      assert.match(local.headers.get('access-control-allow-headers') ?? '', /Authorization/i)
    })
  })

  it('bridges tools as OpenAI tool_calls and keeps the tool result in the conversation', async () => {
    await withGateway({ forceToolCalls: true }, async ({ base }) => {
      const tools = [
        {
          type: 'function',
          function: {
            name: 'read_file',
            description: 'read a file',
            parameters: { type: 'object', properties: { path: { type: 'string' } } },
          },
        },
      ]
      const userMessage = { role: 'user', content: 'read /tmp/x' }
      const first = await postJson(`${base}/v1/chat/completions`, {
        messages: [userMessage],
        tools,
      })
      assert.equal(first.status, 200)
      assert.equal(first.body.choices[0].finish_reason, 'tool_calls')
      const call = first.body.choices[0].message.tool_calls[0]
      assert.equal(call.id, 'call_mock_1')
      assert.equal(call.type, 'function')
      assert.equal(call.function.name, 'read_file')
      assert.equal(call.function.arguments, '{"path":"/tmp/x"}')

      const streamed = await fetch(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: [userMessage], tools, stream: true }),
      })
      const streamText = await streamed.text()
      const events = parseSse(streamText)
      const toolChunk = events.find((event) => event.choices?.[0]?.delta?.tool_calls)
      assert.ok(toolChunk, 'streaming tool call chunk missing')
      assert.equal(toolChunk.choices[0].delta.tool_calls[0].function.name, 'read_file')
      assert.ok(events.some((event) => event.choices?.[0]?.finish_reason === 'tool_calls'))

      const history = [
        userMessage,
        { role: 'assistant', content: null, tool_calls: [call] },
        { role: 'tool', tool_call_id: call.id, content: 'file contents' },
      ]
      const second = await postJson(`${base}/v1/chat/completions`, {
        messages: history,
        tools,
      })
      assert.equal(second.status, 200)
      assert.match(second.body.choices[0].message.content, /^MOCKuserassistanttool:/)
    })
  })

  it('requires the local token when one is configured', async () => {
    await withGateway({ apiToken: 'local-token-123456' }, async ({ base }) => {
      const denied = await getJson(`${base}/v1/models`)
      assert.equal(denied.status, 401)
      assert.equal(denied.body.error.code, 'AUTH')

      const wrong = await getJson(`${base}/v1/models`, {
        headers: { Authorization: 'Bearer nope' },
      })
      assert.equal(wrong.status, 401)

      const ok = await getJson(`${base}/v1/models`, {
        headers: { Authorization: 'Bearer local-token-123456' },
      })
      assert.equal(ok.status, 200)

      const health = await getJson(`${base}/health`)
      assert.equal(health.status, 200, 'health stays open for the local UI')
    })
  })

  it('updates the default model through the control endpoint', async () => {
    await withGateway({ controlToken: 'control-1' }, async ({ base }) => {
      const denied = await postJson(`${base}/internal/config`, { defaultModel: 'cursor-auto' })
      assert.equal(denied.status, 401)

      const updated = await postJson(`${base}/internal/config`, { defaultModel: 'cursor-auto' }, {
        headers: { 'x-cursor-bridge-control': 'control-1' },
      })
      assert.equal(updated.status, 200)
      assert.equal(updated.body.defaultModel, 'cursor-auto')

      const completion = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'default model' }],
      })
      assert.equal(completion.body.model, 'cursor-auto')
    })
  })

  it('cancels the run when the client disconnects', async () => {
    await withGateway({ chunkDelayMs: 60 }, async ({ base }) => {
      const controller = new AbortController()
      const response = await fetch(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: [{ role: 'user', content: 'abort me please' }],
          stream: true,
        }),
        signal: controller.signal,
      })
      const reader = response.body.getReader()
      await reader.read()
      controller.abort()
      try {
        await reader.read()
      } catch {
        /* expected */
      }

      const deadline = Date.now() + 3000
      let cancelled = 0
      while (Date.now() < deadline) {
        const health = await getJson(`${base}/health`)
        cancelled = health.body.stats.cancelledRuns
        if (cancelled > 0) break
        await delay(50)
      }
      assert.ok(cancelled >= 1, 'cancelledRuns must increase after a disconnect')
    })
  })

  it('isolates concurrent streams', async () => {
    await withGateway({ chunkDelayMs: 40 }, async ({ base }) => {
      const request = (prompt) =>
        fetch(`${base}/v1/chat/completions`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            messages: [{ role: 'user', content: prompt }],
            stream: true,
          }),
        })
      const [a, b] = await Promise.all([request('first concurrent'), request('second concurrent')])
      const [textA, textB] = await Promise.all([a.text(), b.text()])
      const chunksA = parseSse(textA).filter((event) => !event.done)
      const chunksB = parseSse(textB).filter((event) => !event.done)
      assert.ok(chunksA.length > 0 && chunksB.length > 0)
      assert.notEqual(chunksA[0].id, chunksB[0].id, 'ids must not bleed between runs')

      const health = await getJson(`${base}/health`)
      assert.ok(health.body.stats.peakActiveRuns >= 2, 'peakActiveRuns should reach 2')
      assert.equal(health.body.stats.requests >= 2, true)
    })
  })

  it('returns 409 SESSION_BUSY for the same session (M2)', async () => {
    await withGateway({ chunkDelayMs: 80 }, async ({ base }) => {
      const payload = {
        messages: [{ role: 'user', content: 'busy please' }],
        stream: true,
        session_id: 'same-session-busy',
      }
      const first = await fetch(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      // Second request must hit while the first stream is still open.
      const second = await postJson(`${base}/v1/chat/completions`, payload)
      assert.equal(second.status, 409)
      assert.equal(second.body.error.code, 'SESSION_BUSY')
      await first.text()
    })
  })

  it('ignores sampling params Cursor does not honor (P4)', async () => {
    await withGateway({}, async ({ base }) => {
      const allowed = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'hi' }],
        max_completion_tokens: 1024,
        max_tokens: 16,
        temperature: 0.2,
        top_p: 0.9,
        response_format: { type: 'text' },
      })
      assert.equal(allowed.status, 200)
      assert.equal(allowed.body.choices[0].message.role, 'assistant')

      const image = await postJson(`${base}/v1/chat/completions`, {
        messages: [
          {
            role: 'user',
            content: [{ type: 'image_url', image_url: { url: 'data:image/png;base64,xx' } }],
          },
        ],
      })
      assert.equal(image.status, 400)
      assert.equal(image.body.error.code, 'INVALID_REQUEST')
    })
  })

  it('returns 429 when global concurrency is saturated (P9)', async () => {
    await withGateway({ chunkDelayMs: 80, maxConcurrentRuns: 1 }, async ({ base }) => {
      const first = await fetch(`${base}/v1/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: [{ role: 'user', content: 'hold the slot' }],
          stream: true,
          session_id: 'slot-a',
        }),
      })
      const second = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'overflow' }],
        stream: true,
        session_id: 'slot-b',
      })
      assert.equal(second.status, 429)
      assert.equal(second.body.error.code, 'RATE_LIMIT')
      await first.text()
    })
  })

  it('accepts a 200 KB message without truncating it', async () => {
    await withGateway({}, async ({ base }) => {
      const content = 'x'.repeat(200_000)
      const messages = [{ role: 'user', content }]
      const { status, body } = await postJson(`${base}/v1/chat/completions`, { messages })
      assert.equal(status, 200)
      assert.equal(body.choices[0].message.content, mockContent(messages))
      assert.ok(body.usage.prompt_tokens >= 50_000)
    })
  })
})

describe('configuration and redaction', () => {
  it('mock mode never reads CURSOR_API_KEY', () => {
    const read = []
    const env = new Proxy(
      { ...process.env, CURSOR_BRIDGE_MOCK: '1' },
      {
        get(target, property) {
          if (property === 'CURSOR_API_KEY') {
            read.push('CURSOR_API_KEY')
            throw new Error('mock mode must not read CURSOR_API_KEY')
          }
          return target[property]
        },
      },
    )
    const config = loadConfig([], env)
    assert.equal(config.mock, true)
    assert.equal(config.apiKey, null)
    assert.deepEqual(read, [])

    const mockSource = readFileSync(join(root, 'dist-node', 'gateway', 'mock-backend.js'), 'utf8')
    // The doc comment may mention the variable; the code must never read it.
    const envRead = /process\.env\s*(?:\.\s*CURSOR_API_KEY|\[\s*['"]CURSOR_API_KEY)/.test(mockSource)
    assert.equal(envRead, false)
  })

  it('parses CLI arguments and env overrides', () => {
    const config = loadConfig(
      ['--port', '4100', '--default-model', 'cursor-auto', '--parent-pid', '4242'],
      { CURSOR_BRIDGE_MOCK: '0', CURSOR_API_KEY: 'sk-test-key-1234' },
    )
    assert.equal(config.port, 4100)
    assert.equal(config.defaultModel, 'cursor-auto')
    assert.equal(config.parentPid, 4242)
    assert.equal(config.mock, false)
    assert.equal(config.apiKey, 'sk-test-key-1234')
    assert.equal(config.host, '127.0.0.1')
  })

  it('redacts secrets in log lines and masks keys for display', () => {
    const logger = new Logger({ minLevel: 'debug', secrets: ['sk-live-secret-9876'] })
    const entry = logger.info('app', 'using key sk-live-secret-9876 and sk-other-key-1234', {
      authorization: 'Bearer abcdefghijklmnop',
    })
    assert.equal(entry.message.includes('sk-live-secret-9876'), false)
    assert.equal(entry.message.includes('sk-other-key-1234'), false)
    assert.match(entry.message, /sk-\*\*\*/)
    assert.equal((entry.detail ?? '').includes('abcdefghijklmnop'), false)
    assert.equal(redact('CURSOR_API_KEY=sk-abc123456789').includes('sk-abc123456789'), false)
    assert.equal(maskKey('sk-abcdefgh1234'), 'sk-…1234')
    assert.equal(maskKey(null), null)

    // S3: Cursor also issues `key_...` credentials.
    const keyed = redact('old credential key_9f8e7d6c5b4a39281706 was rejected')
    assert.equal(keyed.includes('key_9f8e7d6c5b4a39281706'), false)
    assert.match(keyed, /key_\*\*\*/)
    assert.equal(maskKey('key_abcdefgh1234'), 'key_…1234')
  })

  it('derives stable session keys', () => {
    const messages = [
      { role: 'system', content: 'you are a bridge' },
      { role: 'user', content: 'hello' },
    ]
    const a = sessionKeyFor({ model: 'cursor-auto', messages })
    const b = sessionKeyFor({ model: 'cursor-auto', messages })
    assert.equal(a, b)
    const turn2 = [...messages, { role: 'assistant', content: 'hi' }, { role: 'user', content: 'again' }]
    assert.equal(sessionKeyFor({ model: 'cursor-auto', messages: turn2 }), a)
    assert.notEqual(sessionKeyFor({ model: 'cursor-composer-2', messages }), a)
    const hinted = sessionKeyFor({ model: 'cursor-auto', messages, hint: 'thread-1' })
    assert.match(hinted, /^hint:/)
    assert.equal(hinted, sessionKeyFor({ model: 'other-model', messages, hint: 'thread-1' }))
  })

  it('keeps preload channel names in sync with the shared protocol', () => {
    const protocol = readFileSync(join(root, 'shared', 'protocol.ts'), 'utf8')
    const preload = readFileSync(join(root, 'electron', 'preload.cjs'), 'utf8')
    const channels = (text) => (text.match(/'cb:[a-z:-]+'/g) ?? []).map((value) => value.slice(1, -1))
    const fromProtocol = new Set(channels(protocol))
    const fromPreload = new Set(channels(preload))
    assert.deepEqual([...fromProtocol].sort(), [...fromPreload].sort())
  })
})

describe('security: local token, CORS and control endpoints (S1/S2/S4)', () => {
  it('requires the bearer token for every /v1/* endpoint', async () => {
    await withGateway({ apiToken: TEST_TOKEN }, async ({ base }) => {
      const anonymous = await getJson(`${base}/v1/models`)
      assert.equal(anonymous.status, 401)
      assert.equal(anonymous.body.error.code, 'AUTH')

      const wrong = await getJson(`${base}/v1/models`, {
        headers: { Authorization: `Bearer ${'b'.repeat(64)}` },
      })
      assert.equal(wrong.status, 401)

      const ok = await getJson(`${base}/v1/models`, {
        headers: { Authorization: `Bearer ${TEST_TOKEN}` },
      })
      assert.equal(ok.status, 200)
      assert.equal(ok.headers.get('access-control-allow-origin'), null)

      const chat = await postJson(`${base}/v1/chat/completions`, {
        messages: [{ role: 'user', content: 'hi' }],
      })
      assert.equal(chat.status, 401)
      assert.equal(chat.body.error.code, 'AUTH')

      // Health stays open but must not leak the token or the Cursor key.
      const health = await getJson(`${base}/health`)
      assert.equal(health.status, 200)
      assert.equal(JSON.stringify(health.body).includes(TEST_TOKEN), false)
      assert.equal(Object.prototype.hasOwnProperty.call(health.body, 'token'), false)
      assert.equal(Object.prototype.hasOwnProperty.call(health.body, 'apiKey'), false)
    })
  })

  it('refuses /v1/* when no token is configured and anonymity is not allowed', async () => {
    await withGateway({ allowAnonymous: false }, async ({ base }) => {
      const denied = await getJson(`${base}/v1/models`)
      assert.equal(denied.status, 401)
      assert.match(denied.body.error.message, /token is not configured/)
    })
    await withGateway({ allowAnonymous: true }, async ({ base }) => {
      assert.equal((await getJson(`${base}/v1/models`)).status, 200)
    })
  })

  it('rejects foreign origins and never answers with ACAO:*', async () => {
    await withGateway({ apiToken: TEST_TOKEN }, async ({ base }) => {
      const foreign = { Authorization: `Bearer ${TEST_TOKEN}`, Origin: 'https://evil.example' }
      const blocked = await getJson(`${base}/v1/models`, { headers: foreign })
      assert.equal(blocked.status, 403)
      assert.equal(blocked.body.error.code, 'AUTH')
      assert.equal(blocked.headers.get('access-control-allow-origin'), null)

      const preflight = await fetch(`${base}/v1/chat/completions`, {
        method: 'OPTIONS',
        headers: { Origin: 'https://evil.example' },
      })
      assert.equal(preflight.status, 403)
      assert.equal(preflight.headers.get('access-control-allow-origin'), null)

      const localOrigin = 'http://127.0.0.1:5173'
      const allowed = await getJson(`${base}/v1/models`, {
        headers: { ...foreign, Origin: localOrigin },
      })
      assert.equal(allowed.status, 200)
      assert.equal(allowed.headers.get('access-control-allow-origin'), localOrigin)
      assert.match(allowed.headers.get('access-control-expose-headers') ?? '', /X-Cursor-Bridge-Code/)

      const localPreflight = await fetch(`${base}/v1/models`, {
        method: 'OPTIONS',
        headers: { Origin: localOrigin },
      })
      assert.equal(localPreflight.status, 204)
      assert.equal(localPreflight.headers.get('access-control-allow-origin'), localOrigin)

      // The packaged UI runs from file:// (opaque origin `null`) — it must keep
      // working, and it still needs the token.
      const fileOrigin = await getJson(`${base}/v1/models`, {
        headers: { ...foreign, Origin: 'null' },
      })
      assert.equal(fileOrigin.status, 200)
      assert.equal(fileOrigin.headers.get('access-control-allow-origin'), 'null')
    })
  })

  it('answers HEAD /v1/models like GET but without a body (P3)', async () => {
    await withGateway({ apiToken: TEST_TOKEN }, async ({ base }) => {
      const headers = { Authorization: `Bearer ${TEST_TOKEN}` }
      const head = await fetch(`${base}/v1/models`, { method: 'HEAD', headers })
      assert.equal(head.status, 200)
      assert.match(head.headers.get('content-type') ?? '', /application\/json/)
      assert.equal(await head.text(), '')

      const h1 = await fetch(`${base}/v1/models/cursor-composer-2`, { method: 'HEAD', headers })
      assert.equal(h1.status, 200)
      assert.equal(await h1.text(), '')
    })
  })

  it('keeps control endpoints behind the control token (S4)', async () => {
    await withGateway({ controlToken: 'control-token-1' }, async ({ base }) => {
      const denied = await postJson(`${base}/internal/config`, { defaultModel: 'cursor-auto' })
      assert.equal(denied.status, 401)

      // Query-string tokens would leak into proxy logs; header only.
      const viaQuery = await postJson(
        `${base}/internal/config?token=control-token-1`,
        { defaultModel: 'cursor-auto' },
      )
      assert.equal(viaQuery.status, 401)

      const ok = await postJson(
        `${base}/internal/config`,
        { defaultModel: 'cursor-auto' },
        { headers: { 'x-cursor-bridge-control': 'control-token-1' } },
      )
      assert.equal(ok.status, 200)
    })

    await withGateway({}, async ({ base }) => {
      // Standalone CLI (no control token): loopback without Origin is allowed…
      const allowed = await postJson(`${base}/internal/config`, { defaultModel: 'cursor-auto' })
      assert.equal(allowed.status, 200)
      // …but a browser-ish caller is not.
      const foreign = await postJson(
        `${base}/internal/config`,
        { defaultModel: 'cursor-auto' },
        { headers: { Origin: 'http://127.0.0.1:1' } },
      )
      assert.equal(foreign.status, 401)
    })
  })
})

describe('observability (P7)', () => {
  it('counts a failing /v1/models exactly once', async () => {
    const failing = {
      mode: 'mock',
      supportsTools: false,
      async listModels() {
        throw new GatewayError('SERVER', 'catalog exploded')
      },
      async *run() {},
      cancel() {},
      sessionCount() {
        return 0
      },
      async clearSessions() {},
      async close() {},
    }
    await withGateway({ backend: failing }, async ({ base }) => {
      const models = await getJson(`${base}/v1/models`)
      assert.equal(models.status, 500)
      assert.equal(models.body.error.code, 'SERVER')
      const health = await getJson(`${base}/health`)
      assert.equal(health.body.stats.errors, 1)
    })
  })
})
