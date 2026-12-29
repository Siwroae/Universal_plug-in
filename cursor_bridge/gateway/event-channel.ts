import type { RunEvent } from './backend.js'

/** Soft cap so a stalled consumer cannot grow the queue without bound (P9). */
export const DEFAULT_EVENT_QUEUE_LIMIT = 4096

/**
 * One producer (the agent's run pump) and one consumer (the HTTP response of
 * the current turn) connected through a queue.
 *
 * Why a queue instead of an async generator: a Cursor run outlives a single
 * HTTP request when the model calls a tool. The OpenAI protocol finishes the
 * response with `finish_reason: "tool_calls"` and resumes the *same* run on the
 * next request, so events produced between turns must be buffered and the
 * producer must never be tied to the consumer's iteration lifetime.
 */
export class EventChannel {
  private queue: RunEvent[] = []
  private attached = false
  private ended = true
  private wake: (() => void) | null = null
  private closeError: Error | null = null
  private readonly maxQueue: number

  constructor(maxQueue: number = DEFAULT_EVENT_QUEUE_LIMIT) {
    this.maxQueue = Math.max(1, maxQueue)
  }

  /** Begin a turn. Throws if a consumer is already attached. */
  startTurn(): void {
    if (this.attached) {
      throw new Error('channel busy: a turn is already being consumed')
    }
    this.attached = true
    this.ended = false
    this.closeError = null
  }

  endTurn(): void {
    this.attached = false
  }

  get isAttached(): boolean {
    return this.attached
  }

  get queued(): number {
    return this.queue.length
  }

  push(event: RunEvent): void {
    if (this.queue.length >= this.maxQueue) {
      // Fail the turn instead of buffering forever (P9).
      this.end(
        new Error(
          `event queue exceeded soft limit of ${this.maxQueue}; consumer too slow or run stalled`,
        ),
      )
      return
    }
    this.queue.push(event)
    this.notify()
  }

  end(error?: Error): void {
    this.ended = true
    this.closeError = error ?? null
    this.notify()
  }

  /** Drop buffered events (used when a session is reset). */
  reset(error?: Error): void {
    this.queue.length = 0
    this.end(error)
  }

  /**
   * Accept events again on the turn that is already attached.
   * `reset()` closes the channel; a follow-up that is not a tool result
   * still has to answer the same HTTP request.
   */
  reopen(): void {
    this.queue.length = 0
    this.ended = false
    this.closeError = null
  }

  private notify(): void {
    const wake = this.wake
    this.wake = null
    if (wake) wake()
  }

  async *iterate(): AsyncIterable<RunEvent> {
    for (;;) {
      const next = this.queue.shift()
      if (next) {
        yield next
        continue
      }
      if (this.ended) {
        if (this.closeError) throw this.closeError
        return
      }
      await new Promise<void>((resolve) => {
        this.wake = resolve
      })
    }
  }
}
