/**
 * Secret redaction used by every log sink (gateway stdout/file, Electron ring
 * buffer and any message that reaches the renderer).
 *
 * Rule: a secret must never survive into a log line, an error message or the
 * UI. Known secrets (the API key we were handed) are replaced literally first,
 * then well-known shapes are scrubbed.
 */

const STATIC_RULES: ReadonlyArray<readonly [RegExp, string]> = [
  // Cursor / OpenAI style keys: sk-... / sk-proj-...
  [/\bsk-[A-Za-z0-9_-]{4,}/g, 'sk-***'],
  // Cursor also hands out `key_...` credentials (S3); scrub any that is not the
  // configured one too, e.g. an old key pasted into a log or echoed by the SDK.
  [/\bkey_[A-Za-z0-9_-]{8,}/g, 'key_***'],
  // Bearer tokens in headers or log lines
  [/(bearer\s+)[A-Za-z0-9._~+/=-]{8,}/gi, '$1***'],
  // env style assignments
  [/((?:CURSOR_API_KEY|CURSOR_BRIDGE_API_TOKEN|CURSOR_BRIDGE_CONTROL_TOKEN)\s*[=:]\s*)["']?[^\s"',;}]+/gi, '$1***'],
  // json fields
  [/(["']?(?:api[_-]?key|apiKey|access[_-]?token|authorization)["']?\s*[:=]\s*)["'][^"']*["']/gi, '$1"***"'],
  // query string tokens
  [/([?&](?:api[_-]?key|key|token|access_token)=)[^&\s]+/gi, '$1***'],
]

export function redact(input: unknown, secrets: readonly string[] = []): string {
  let text: string
  if (typeof input === 'string') {
    text = input
  } else if (input instanceof Error) {
    text = input.stack ?? `${input.name}: ${input.message}`
  } else {
    try {
      text = JSON.stringify(input)
    } catch {
      text = String(input)
    }
  }

  for (const secret of secrets) {
    if (typeof secret === 'string' && secret.length >= 6) {
      text = text.split(secret).join('***')
    }
  }

  for (const [pattern, replacement] of STATIC_RULES) {
    text = text.replace(pattern, replacement as string)
  }
  return text
}

/** Build a partially masked key for display: only the trailing 4 chars survive. */
export function maskKey(key: string | null | undefined): string | null {
  if (!key) return null
  const tail = key.slice(-4)
  const prefix = key.startsWith('sk-') ? 'sk-' : key.startsWith('key_') ? 'key_' : ''
  return `${prefix}…${tail}`
}
