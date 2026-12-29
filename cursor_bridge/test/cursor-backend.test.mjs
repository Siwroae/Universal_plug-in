import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, it } from 'node:test'
import { CursorBackend } from '../dist-node/gateway/cursor-backend.js'
import { Logger } from '../dist-node/gateway/log.js'

/**
 * P1/P2 regression tests for the Cursor backend's session state machine.
 *
 * A deterministic fake SDK (injected through the `sdkLoader` test seam) lets us
 * drive the *real* CursorBackend code — cancel, channel reset, pump guards —
 * without a Cursor account or network. The fake run deliberately ignores
 * `cancel()` and keeps emitting text, which is the worst case the review
 * reproduced: "abort, then immediately resend on the same conversation".
 */

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function assistantText(runId, text) {
  return {
    type: 'assistant',
    agent_id: 'agent-1',
    run_id: runId,
    message: { role: 'assistant', content: [{ type: 'text', text }] },
  }
}

function makeRun(id, script, options) {
  let cancelled = false
  return {
    id,
    agentId: 'agent-1',
    status: 'running',
    supports: () => true,
    unsupportedReason: () => undefined,
    async *stream() {
      yield* script({
        isCancelled: () => cancelled,
        customTools: options?.local?.customTools ?? {},
      })
    },
    async conversation() {
      return []
    },
    async wait() {
      return { id, status: 'finished' }
    },
    async cancel() {
      cancelled = true
    },
    onDidChangeStatus() {
      return () => {}
    },
  }
}

/** Each `send()` consumes the next script; the last one repeats. */
function createFakeSdk(scripts, { sendDelayMs = 0 } = {}) {
  const sends = []
  let index = 0
  let createCount = 0
  const agent = {
    agentId: 'agent-1',
    model: undefined,
    async send(text, options) {
      if (sendDelayMs > 0) await sleep(sendDelayMs)
      const script = scripts[index] ?? scripts[scripts.length - 1]
      index += 1
      sends.push({ text, options })
      return makeRun(`run-${index}`, script, options)
    },
    close() {},
    async reload() {},
    async listArtifacts() {
      return []
    },
    async downloadArtifact() {
      return Buffer.alloc(0)
    },
    async getUsage() {
      return { usage: {} }
    },
    async summarize() {
      return makeRun('summary', async function* () {})
    },
    async [Symbol.asyncDispose]() {},
  }
  const sdk = {
    Agent: {
      create: async () => {
        createCount += 1
        return agent
      },
    },
    Cursor: { models: { list: async () => [{ id: 'fake-model', displayName: 'Fake' }] } },
  }
  return { sdk, sends, createCount: () => createCount }
}

function createBackend(sdk, extras = {}) {
  const workspaceDir = mkdtempSync(join(tmpdir(), 'cursor-bridge-test-'))
  const backend = new CursorBackend({
    apiKey: 'test-not-a-real-key',
    defaultModel: 'fake-model',
    workspaceDir,
    logger: new Logger({ minLevel: 'error' }),
    sdkLoader: async () => sdk,
    toolFlushDelayMs: 0,
    ...extras,
  })
  return {
    backend,
    async dispose() {
      await backend.close()
      rmSync(workspaceDir, { recursive: true, force: true })
    },
  }
}

async function collect(iterator, limit = 8) {
  const events = []
  for (let index = 0; index < limit; index += 1) {
    const next = await Promise.race([
      iterator.next(),
      sleep(500).then(() => ({ timedOut: true })),
    ])
    if (next.timedOut) break
    if (next.done) break
    events.push(next.value)
  }
  return events
}

describe('CursorBackend cancellation (P1)', () => {
  it('never leaks text from an aborted run into the next turn', async () => {
    const { sdk, sends } = createFakeSdk([
      // Worst case: the old run keeps producing even after cancel().
      async function* first() {
        await sleep(30)
        yield assistantText('run-1', 'LEFTOVER-FROM-ABORTED-RUN')
        await sleep(10)
        yield assistantText('run-1', '-MORE-LEFTOVER')
      },
      async function* second() {
        yield assistantText('run-2', 'SECOND-TURN')
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const firstIterator = backend.run({
        sessionKey: 's1',
        messages: [{ role: 'user', content: 'one' }],
        model: 'fake-model',
        tools: [],
        signal: new AbortController().signal,
      })[Symbol.asyncIterator]()

      const pendingFirst = firstIterator.next()
      await sleep(5)

      backend.cancel('s1')
      const firstResult = await pendingFirst
      assert.equal(firstResult.done, true, 'cancelling must end the current turn immediately')

      // Immediately resend on the same conversation (the bug scenario).
      const secondEvents = await collect(
        backend.run({
          sessionKey: 's1',
          messages: [
            { role: 'user', content: 'one' },
            { role: 'assistant', content: '' },
            { role: 'user', content: 'two' },
          ],
          model: 'fake-model',
          tools: [],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )

      const text = secondEvents
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text.includes('LEFTOVER'), false, `leftover leaked: ${text}`)
      assert.equal(text, 'SECOND-TURN')
      assert.equal(sends.length, 2, 'the follow-up must start a fresh run, not resume the aborted one')
    } finally {
      await dispose()
    }
  })

  it('drops late events from a superseded run instead of closing the new turn', async () => {
    const { sdk } = createFakeSdk([
      async function* first() {
        await sleep(20)
        yield assistantText('run-1', 'STALE')
        await sleep(20)
        yield assistantText('run-1', 'STALE-2')
      },
      async function* second() {
        await sleep(40)
        yield assistantText('run-2', 'FRESH')
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const first = backend.run({
        sessionKey: 's2',
        messages: [{ role: 'user', content: 'one' }],
        model: 'fake-model',
        tools: [],
        signal: new AbortController().signal,
      })[Symbol.asyncIterator]()
      const pending = first.next()
      await sleep(2)
      backend.cancel('s2')
      await pending

      const events = await collect(
        backend.run({
          sessionKey: 's2',
          messages: [
            { role: 'user', content: 'one' },
            { role: 'assistant', content: '' },
            { role: 'user', content: 'again' },
          ],
          model: 'fake-model',
          tools: [],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = events
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text, 'FRESH')
    } finally {
      await dispose()
    }
  })
})

describe('CursorBackend tool hold (P2)', () => {
  it('resets a wedged session when the client cannot return a tool result', async () => {
    const { sdk, sends } = createFakeSdk([
      async function* toolRun({ customTools }) {
        // P2: the model asks for a tool; the client is expected to answer with
        // role:"tool". The test page never does, so the backend must not wedge.
        const result = await customTools.read_file.execute({ path: '/tmp/x' }, { toolCallId: 'call_t1' })
        yield assistantText('run-tool', `after-tool:${result}`)
      },
      async function* plainRun() {
        yield assistantText('run-plain', 'RECOVERED')
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const tools = [
        {
          type: 'function',
          function: {
            name: 'read_file',
            parameters: { type: 'object', properties: { path: { type: 'string' } } },
          },
        },
      ]

      const firstEvents = await collect(
        backend.run({
          sessionKey: 's3',
          messages: [{ role: 'user', content: 'read a file' }],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        2,
      )
      const toolCall = firstEvents.find((event) => event.type === 'tool_call')
      assert.ok(toolCall, 'the fake run must surface an OpenAI tool_call')

      // A client that answers with a normal user message (no role:"tool")
      // must get a reply on this same request, not a 400.
      const recovered = await collect(
        backend.run({
          sessionKey: 's3',
          messages: [
            { role: 'user', content: 'read a file' },
            { role: 'assistant', content: '' },
            { role: 'user', content: 'never mind' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = recovered
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text, 'RECOVERED')
      assert.ok(sends.length >= 2)
    } finally {
      await dispose()
    }
  })

  it('resumes a held tool when a user message follows the tool result', async () => {
    const { sdk, sends } = createFakeSdk([
      async function* toolRun({ customTools }) {
        const result = await customTools.read_file.execute({ path: '/tmp/x' }, { toolCallId: 'call_t1' })
        yield assistantText('run-tool', `after-tool:${result}`)
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const tools = [
        {
          type: 'function',
          function: {
            name: 'read_file',
            parameters: { type: 'object', properties: { path: { type: 'string' } } },
          },
        },
      ]
      await collect(
        backend.run({
          sessionKey: 's4',
          messages: [{ role: 'user', content: 'read a file' }],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        2,
      )

      const continued = await collect(
        backend.run({
          sessionKey: 's4',
          messages: [
            { role: 'user', content: 'read a file' },
            { role: 'assistant', content: 'looking' },
            { role: 'tool', tool_call_id: 'call_t1', content: 'FILE-BODY' },
            { role: 'user', content: 'continue' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = continued
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text, 'after-tool:FILE-BODY')
      assert.equal(sends.length, 1)
    } finally {
      await dispose()
    }
  })

  it('renames prompt to question when the tool schema requires question', async () => {
    const { sdk } = createFakeSdk([
      async function* ask({ customTools }) {
        await customTools.ask_user.execute(
          {
            title: '刚才打包结果确认',
            questions: [
              { id: 'mode', prompt: '哪种方式？', options: [{ id: 'zip', label: 'zip' }] },
              { id: 'console', prompt: '窗口情况？', question: '已有问题', options: [] },
            ],
          },
          { toolCallId: 'call_q' },
        )
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const events = await collect(
        backend.run({
          sessionKey: 'ask',
          messages: [{ role: 'user', content: 'ask' }],
          model: 'fake-model',
          tools: [
            {
              type: 'function',
              function: {
                name: 'ask_user',
                parameters: {
                  type: 'object',
                  required: ['questions'],
                  properties: {
                    title: { type: 'string' },
                    questions: {
                      type: 'array',
                      items: {
                        type: 'object',
                        required: ['id', 'question', 'options'],
                        properties: {
                          id: { type: 'string' },
                          question: { type: 'string' },
                          options: { type: 'array' },
                        },
                      },
                    },
                  },
                },
              },
            },
          ],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        2,
      )
      const call = events.find((event) => event.type === 'tool_call')
      assert.ok(call)
      const args = JSON.parse(call.arguments)
      assert.equal(args.questions[0].question, '哪种方式？')
      assert.equal(args.questions[0].prompt, undefined)
      assert.equal(args.questions[1].question, '已有问题')
      assert.equal(args.questions[1].prompt, undefined)
    } finally {
      await dispose()
    }
  })
})

describe('CursorBackend cancel during send (H1)', () => {
  it('does not adopt a run that resolved after cancel', async () => {
    const { sdk, sends } = createFakeSdk(
      [
        async function* aborted() {
          yield assistantText('run-1', 'SHOULD-NOT-LEAK')
        },
        async function* next() {
          yield assistantText('run-2', 'AFTER-CANCEL')
        },
      ],
      { sendDelayMs: 40 },
    )
    const { backend, dispose } = createBackend(sdk)
    try {
      const first = backend.run({
        sessionKey: 'h1',
        messages: [{ role: 'user', content: 'one' }],
        model: 'fake-model',
        tools: [],
        signal: new AbortController().signal,
      })[Symbol.asyncIterator]()
      const pending = first.next()
      await sleep(5)
      backend.cancel('h1')
      const firstResult = await pending
      assert.equal(firstResult.done, true)

      const events = await collect(
        backend.run({
          sessionKey: 'h1',
          messages: [
            { role: 'user', content: 'one' },
            { role: 'assistant', content: '' },
            { role: 'user', content: 'two' },
          ],
          model: 'fake-model',
          tools: [],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = events
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text.includes('SHOULD-NOT-LEAK'), false, `leaked: ${text}`)
      assert.equal(text, 'AFTER-CANCEL')
      assert.equal(sends.length, 2)
    } finally {
      await dispose()
    }
  })
})

describe('CursorBackend history replay (H2)', () => {
  it('replays prior turns when the model switch rebuilds the agent', async () => {
    const { sdk, sends } = createFakeSdk([
      async function* first() {
        yield assistantText('run-1', 'hello')
      },
      async function* second() {
        yield assistantText('run-2', 'again')
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      await collect(
        backend.run({
          sessionKey: 'h2',
          messages: [
            { role: 'system', content: 'be brief' },
            { role: 'user', content: 'hi' },
          ],
          model: 'fake-model',
          tools: [],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )

      await collect(
        backend.run({
          sessionKey: 'h2',
          messages: [
            { role: 'system', content: 'be brief' },
            { role: 'user', content: 'hi' },
            { role: 'assistant', content: 'hello' },
            { role: 'user', content: 'more' },
          ],
          model: 'other-model',
          tools: [],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )

      assert.equal(sends.length, 2)
      assert.match(sends[0].text, /be brief/)
      assert.match(sends[0].text, /hi/)
      assert.match(sends[1].text, /be brief/)
      assert.match(sends[1].text, /hi/)
      assert.match(sends[1].text, /\[assistant\]/)
      assert.match(sends[1].text, /hello/)
      assert.match(sends[1].text, /more/)
    } finally {
      await dispose()
    }
  })
})

describe('CursorBackend tool hold timeout (H3)', () => {
  it('surfaces TIMEOUT on the next request after a hold expires', async () => {
    const { sdk } = createFakeSdk([
      async function* toolRun({ customTools }) {
        await customTools.read_file.execute({ path: '/tmp/x' }, { toolCallId: 'call_t1' })
        yield assistantText('run-tool', 'should-not-run')
      },
    ])
    const { backend, dispose } = createBackend(sdk, { toolHoldTimeoutMs: 40 })
    try {
      const firstEvents = await collect(
        backend.run({
          sessionKey: 'h3',
          messages: [{ role: 'user', content: 'read' }],
          model: 'fake-model',
          tools: [
            {
              type: 'function',
              function: {
                name: 'read_file',
                parameters: { type: 'object', properties: { path: { type: 'string' } } },
              },
            },
          ],
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        2,
      )
      assert.ok(firstEvents.find((event) => event.type === 'tool_call'))

      await sleep(80)

      await assert.rejects(
        async () => {
          for await (const _event of backend.run({
            sessionKey: 'h3',
            messages: [
              { role: 'user', content: 'read' },
              { role: 'assistant', content: '' },
              { role: 'user', content: 'still waiting?' },
            ],
            model: 'fake-model',
            tools: [],
            signal: new AbortController().signal,
          })) {
            /* drain */
          }
        },
        (error) =>
          error &&
          (error.code === 'TIMEOUT' || /not answered within/i.test(String(error.message))),
      )
    } finally {
      await dispose()
    }
  })
})

describe('CursorBackend parallel tool holds (H5)', () => {
  it('parks multiple tool calls in one turn and resumes them together', async () => {
    const { sdk, sends } = createFakeSdk([
      async function* toolRun({ customTools }) {
        const first = customTools.alpha.execute({ n: 1 }, { toolCallId: 'call_a' })
        const second = customTools.beta.execute({ n: 2 }, { toolCallId: 'call_b' })
        const [a, b] = await Promise.all([first, second])
        yield assistantText('run-tools', `${a}+${b}`)
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const tools = [
        {
          type: 'function',
          function: {
            name: 'alpha',
            parameters: { type: 'object', properties: { n: { type: 'number' } } },
          },
        },
        {
          type: 'function',
          function: {
            name: 'beta',
            parameters: { type: 'object', properties: { n: { type: 'number' } } },
          },
        },
      ]
      const firstEvents = await collect(
        backend.run({
          sessionKey: 'h5',
          messages: [{ role: 'user', content: 'both' }],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        4,
      )
      const calls = firstEvents.filter((event) => event.type === 'tool_call')
      assert.equal(calls.length, 2)
      assert.deepEqual(
        calls.map((event) => event.id).sort(),
        ['call_a', 'call_b'],
      )

      const continued = await collect(
        backend.run({
          sessionKey: 'h5',
          messages: [
            { role: 'user', content: 'both' },
            { role: 'assistant', content: '' },
            { role: 'tool', tool_call_id: 'call_a', content: 'A' },
            { role: 'tool', tool_call_id: 'call_b', content: 'B' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = continued
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text, 'A+B')
      assert.equal(sends.length, 1)
    } finally {
      await dispose()
    }
  })

  it('delivers a tool call that arrives after the first response finished', async () => {
    let releaseSecond = () => {}
    const secondGate = new Promise((resolve) => {
      releaseSecond = resolve
    })
    const { sdk, sends } = createFakeSdk([
      async function* toolRun({ customTools }) {
        const first = customTools.alpha.execute({ n: 1 }, { toolCallId: 'call_a' })
        await secondGate
        const second = customTools.beta.execute({ n: 2 }, { toolCallId: 'call_b' })
        const [a, b] = await Promise.all([first, second])
        yield assistantText('run-tools', `${a}+${b}`)
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    try {
      const tools = [
        {
          type: 'function',
          function: {
            name: 'alpha',
            parameters: { type: 'object', properties: { n: { type: 'number' } } },
          },
        },
        {
          type: 'function',
          function: {
            name: 'beta',
            parameters: { type: 'object', properties: { n: { type: 'number' } } },
          },
        },
      ]
      const firstEvents = await collect(
        backend.run({
          sessionKey: 'h5-late',
          messages: [{ role: 'user', content: 'both' }],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        4,
      )
      assert.deepEqual(
        firstEvents.filter((event) => event.type === 'tool_call').map((event) => event.id),
        ['call_a'],
      )

      releaseSecond()
      await sleep(20)

      const secondEvents = await collect(
        backend.run({
          sessionKey: 'h5-late',
          messages: [
            { role: 'user', content: 'both' },
            { role: 'assistant', content: '' },
            { role: 'tool', tool_call_id: 'call_a', content: 'A' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        4,
      )
      assert.deepEqual(
        secondEvents.filter((event) => event.type === 'tool_call').map((event) => event.id),
        ['call_b'],
      )

      const continued = await collect(
        backend.run({
          sessionKey: 'h5-late',
          messages: [
            { role: 'user', content: 'both' },
            { role: 'assistant', content: '' },
            { role: 'tool', tool_call_id: 'call_a', content: 'A' },
            { role: 'tool', tool_call_id: 'call_b', content: 'B' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = continued
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text, 'A+B')
      assert.equal(sends.length, 1)
    } finally {
      await dispose()
    }
  })

  it('returns tools already handed to another request instead of holding the stream', async () => {
    let releaseSecond = () => {}
    const secondGate = new Promise((resolve) => {
      releaseSecond = resolve
    })
    const { sdk, sends } = createFakeSdk([
      async function* toolRun({ customTools }) {
        const first = customTools.alpha.execute({ n: 1 }, { toolCallId: 'call_a' })
        await secondGate
        const second = customTools.beta.execute({ n: 2 }, { toolCallId: 'call_b' })
        const [a, b] = await Promise.all([first, second])
        yield assistantText('run-tools', `${a}+${b}`)
      },
    ])
    const { backend, dispose } = createBackend(sdk)
    const tools = [
      {
        type: 'function',
        function: {
          name: 'alpha',
          parameters: { type: 'object', properties: { n: { type: 'number' } } },
        },
      },
      {
        type: 'function',
        function: {
          name: 'beta',
          parameters: { type: 'object', properties: { n: { type: 'number' } } },
        },
      },
    ]
    try {
      const first = await collect(
        backend.run({
          sessionKey: 'h5-stolen',
          messages: [{ role: 'user', content: 'both' }],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        4,
      )
      assert.deepEqual(
        first.filter((event) => event.type === 'tool_call').map((event) => event.id),
        ['call_a'],
      )

      releaseSecond()
      await sleep(20)
      const stolen = await collect(
        backend.run({
          sessionKey: 'h5-stolen',
          messages: [
            { role: 'user', content: 'both' },
            { role: 'assistant', content: '' },
            { role: 'tool', tool_call_id: 'call_other', content: 'unrelated' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        4,
      )
      assert.deepEqual(
        stolen.filter((event) => event.type === 'tool_call').map((event) => event.id),
        ['call_b'],
      )

      const resumed = await collect(
        backend.run({
          sessionKey: 'h5-stolen',
          messages: [
            { role: 'user', content: 'both' },
            { role: 'assistant', content: '' },
            { role: 'tool', tool_call_id: 'call_a', content: 'A' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        4,
      )
      assert.deepEqual(
        resumed.filter((event) => event.type === 'tool_call').map((event) => event.id),
        ['call_b'],
      )

      const continued = await collect(
        backend.run({
          sessionKey: 'h5-stolen',
          messages: [
            { role: 'user', content: 'both' },
            { role: 'assistant', content: '' },
            { role: 'tool', tool_call_id: 'call_a', content: 'A' },
            { role: 'tool', tool_call_id: 'call_b', content: 'B' },
          ],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
      )
      const text = continued
        .filter((event) => event.type === 'text')
        .map((event) => event.text)
        .join('')
      assert.equal(text, 'A+B')
      assert.equal(sends.length, 1)
    } finally {
      await dispose()
    }
  })

  it('keeps a parallel tool call that arrives during the flush window', async () => {
    const { sdk } = createFakeSdk([
      async function* toolRun({ customTools }) {
        const first = customTools.alpha.execute({ n: 1 }, { toolCallId: 'call_a' })
        await sleep(40)
        const second = customTools.beta.execute({ n: 2 }, { toolCallId: 'call_b' })
        await Promise.all([first, second])
      },
    ])
    const { backend, dispose } = createBackend(sdk, { toolFlushDelayMs: 120 })
    const tools = [
      {
        type: 'function',
        function: {
          name: 'alpha',
          parameters: { type: 'object', properties: { n: { type: 'number' } } },
        },
      },
      {
        type: 'function',
        function: {
          name: 'beta',
          parameters: { type: 'object', properties: { n: { type: 'number' } } },
        },
      },
    ]
    try {
      const events = await collect(
        backend.run({
          sessionKey: 'h5-flush',
          messages: [{ role: 'user', content: 'both' }],
          model: 'fake-model',
          tools,
          signal: new AbortController().signal,
        })[Symbol.asyncIterator](),
        6,
      )
      assert.deepEqual(
        events.filter((event) => event.type === 'tool_call').map((event) => event.id),
        ['call_a', 'call_b'],
      )
    } finally {
      await dispose()
    }
  })
})
