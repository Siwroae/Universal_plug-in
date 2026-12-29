import { randomBytes } from 'node:crypto'
import { createGatewayServer } from '../dist-node/gateway/http-server.js'
import { Logger } from '../dist-node/gateway/log.js'
import { MockBackend } from '../dist-node/gateway/mock-backend.js'

/**
 * Human-readable mock gateway verification (`npm run verify:mock`).
 *
 * Starts the real HTTP gateway in-process against the deterministic mock
 * backend and prints one line per contract item. Exit code 1 on any failure, so
 * it doubles as a CI smoke. No Cursor API key and no network involved.
 *
 * Since S1 every `/v1/*` call needs the local bearer token, so this script
 * mints one and behaves exactly like DeepSeek Harness would.
 */
const TOKEN = randomBytes(32).toString('hex')
const CONTROL_TOKEN = randomBytes(16).toString('hex')
const AUTH = { Authorization: `Bearer ${TOKEN}` }

const logger = new Logger({ minLevel: 'error' })
const backend = new MockBackend({ logger, chunkDelayMs: 0, forceToolCalls: false })
const server = createGatewayServer({
  backend,
  defaultModel: 'cursor-composer-2',
  version: 'verify',
  apiKeyPresent: true,
  apiToken: TOKEN,
  controlToken: CONTROL_TOKEN,
  logger,
})
const { port } = await server.listen(0)
const base = `http://127.0.0.1:${port}`

let failures = 0
const check = (name, ok, detail = '') => {
  if (!ok) failures += 1
  console.log(`${ok ? '✔' : '✘'} ${name}${detail ? ` ${detail}` : ''}`)
}

async function json(path, init = {}) {
  const response = await fetch(`${base}${path}`, init)
  const text = await response.text()
  return { status: response.status, headers: response.headers, body: text ? JSON.parse(text) : null }
}

function authed(path, init = {}) {
  return json(path, { ...init, headers: { ...AUTH, ...(init.headers ?? {}) } })
}

function post(path, payload, headers = {}) {
  return json(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...AUTH, ...headers },
    body: JSON.stringify(payload),
  })
}

function parseSse(text) {
  return text
    .split('\n')
    .filter((line) => line.startsWith('data: '))
    .map((line) => line.slice(6).trim())
    .map((data) => (data === '[DONE]' ? { done: true } : JSON.parse(data)))
}

try {
  console.log(`Cursor Bridge mock gateway on ${base}/v1`)

  const health = await json('/health')
  check('health', health.status === 200 && health.body.mode === 'mock', `mode=${health.body?.mode}`)
  check(
    'health leaks no token',
    !JSON.stringify(health.body).includes(TOKEN) && !('token' in (health.body ?? {})),
  )

  const anonymous = await json('/v1/models')
  check('S1: /v1/models without token -> 401', anonymous.status === 401 && anonymous.body.error.code === 'AUTH')

  const crossOrigin = await json('/v1/models', {
    headers: { ...AUTH, Origin: 'https://evil.example' },
  })
  check('S1: foreign Origin rejected', crossOrigin.status === 403)
  check(
    'S1: no ACAO for foreign Origin',
    crossOrigin.headers.get('access-control-allow-origin') === null,
    String(crossOrigin.headers.get('access-control-allow-origin')),
  )

  const models = await authed('/v1/models')
  check('models list', models.status === 200 && models.body.data.length >= 2, `${models.body?.data?.length} items`)
  check(
    'S1: local origin echoed',
    (await json('/v1/models', { headers: { ...AUTH, Origin: 'http://127.0.0.1:1234' } })).headers.get(
      'access-control-allow-origin',
    ) === 'http://127.0.0.1:1234',
  )

  const headModels = await authed('/v1/models', { method: 'HEAD' })
  check('P3: HEAD /v1/models -> 200 (no body)', headModels.status === 200 && headModels.body === null)

  const messages = [{ role: 'user', content: '你好 Cursor Bridge' }]
  const completion = await post('/v1/chat/completions', { messages })
  const content = completion.body?.choices?.[0]?.message?.content ?? ''
  check('non-stream completion', completion.status === 200 && /^MOCKuser:[0-9a-f]{8}$/.test(content), content)
  check('usage mapping', typeof completion.body?.usage?.total_tokens === 'number', JSON.stringify(completion.body?.usage ?? {}))

  const streamResponse = await fetch(`${base}/v1/chat/completions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...AUTH },
    body: JSON.stringify({ messages, stream: true, stream_options: { include_usage: true } }),
  })
  const streamText = await streamResponse.text()
  const events = parseSse(streamText)
  const contentChunks = events.filter((event) => !event.done && event.choices?.[0]?.delta?.content)
  const streamed = contentChunks.map((event) => event.choices[0].delta.content).join('')
  check('sse streaming', streamResponse.headers.get('content-type')?.includes('text/event-stream') === true)
  check('sse chunks >= 3', contentChunks.length >= 3, `${contentChunks.length} content chunk(s)`)
  check('sse content matches non-stream', streamed === content)
  check('sse finish_reason stop', events.some((event) => event.choices?.[0]?.finish_reason === 'stop'))
  check('sse [DONE]', streamText.includes('data: [DONE]'))

  const toolCall = await post('/v1/chat/completions', {
    messages: [{ role: 'user', content: '需要工具' }],
    tools: [
      {
        type: 'function',
        function: { name: 'echo', description: 'echo back', parameters: { type: 'object', properties: {} } },
      },
    ],
  })
  check(
    'tool_calls (MOCK_TOOL_CALLS not set -> text)',
    toolCall.body?.choices?.[0]?.finish_reason === 'stop',
    String(toolCall.body?.choices?.[0]?.finish_reason),
  )

  const limited = await post('/v1/chat/completions', { messages: [{ role: 'user', content: 'TRIGGER_429' }] })
  check('rate limit mapping', limited.status === 429 && limited.body.error.code === 'RATE_LIMIT', `retry-after=${limited.headers.get('retry-after')}`)

  const broken = await post('/v1/chat/completions', { messages: [{ role: 'user', content: 'TRIGGER_500' }] })
  check('server error mapping', broken.status === 500 && broken.body.error.code === 'SERVER')

  const unknownModel = await post('/v1/chat/completions', {
    model: 'nope',
    messages: [{ role: 'user', content: 'hi' }],
  })
  check('model_not_found -> 404', unknownModel.status === 404 && unknownModel.body.error.code === 'MODEL_NOT_FOUND')

  const embeddings = await post('/v1/embeddings', { input: 'x' })
  check('unsupported endpoint -> 501', embeddings.status === 501 && embeddings.body.error.code === 'NOT_SUPPORTED')

  const controlWithoutToken = await json('/internal/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ defaultModel: 'cursor-auto' }),
  })
  check('S4: control endpoint without token -> 401', controlWithoutToken.status === 401)

  const stats = (await json('/health')).body.stats
  check('stats counters', stats.requests >= 4 && stats.errors >= 3, JSON.stringify(stats))
} catch (error) {
  failures += 1
  console.error('✘ verification crashed:', error)
} finally {
  await server.close()
}

console.log(failures === 0 ? '\nall checks passed' : `\n${failures} check(s) failed`)
process.exitCode = failures === 0 ? 0 : 1
