// Error reports to Sentry (platform thread "console errors to Sentry",
// 14 Nov 2026). The browser sends its reports to POST /api/errors on this
// Worker (Sentry's "tunnel" option), never straight to Sentry. The Worker:
//   - keeps the real Sentry address (var SENTRY_DSN) out of the page,
//   - takes only error events, nothing else (no sessions, no replays),
//   - removes anything that can name a person, then forwards to Sentry.
// Its own unhandled errors go the same way (reportWorkerError).
// Without SENTRY_DSN nothing leaves the Worker: the route answers 204.
// Grafana reads the Sentry project and sends the alerts (tofu/sentry).

export interface ErrorsEnv {
  SENTRY_DSN?: string
  CONSOLE_ORIGIN?: string
}

// The page's placeholder address (src/lib/error-reports.ts). The SDK needs a
// well-formed address; the Worker swaps in the real one.
export const PLACEHOLDER_DSN = 'https://console@platform.arcforge.au/1'

// A browser report is a few kilobytes. More is not a real error report.
const MAX_REPORT = 64 * 1024

interface Dsn {
  dsn: string
  host: string
  projectId: string
}

function parseDsn(value: string | undefined): Dsn | null {
  if (!value) return null
  try {
    const u = new URL(value)
    const projectId = u.pathname.replace(/^\/+/, '')
    if (u.protocol !== 'https:' || !u.username || !/^\d+$/.test(projectId))
      return null
    return { dsn: value, host: u.host, projectId }
  } catch {
    return null
  }
}

const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g

function redact(text: string): string {
  return text.replace(EMAIL, '[email]')
}

function pathOnly(url: unknown): string | undefined {
  if (typeof url !== 'string') return undefined
  try {
    const u = new URL(url, 'https://platform.invalid')
    return u.pathname
  } catch {
    return undefined
  }
}

type Json = Record<string, unknown>

// Keep only what helps fix the bug: the error, its stack, the page path,
// the browser and the release. No user, no headers, no cookies, no query
// strings, no request bodies, no console lines, no extra data.
function scrubEvent(event: Json): Json {
  const out: Json = {}
  for (const k of [
    'event_id',
    'timestamp',
    'platform',
    'level',
    'logger',
    'release',
    'environment',
    'tags',
    'sdk',
    'fingerprint',
  ])
    if (k in event) out[k] = event[k]

  if (typeof event.message === 'string') out.message = redact(event.message)

  const exception = event.exception as { values?: Json[] } | undefined
  if (Array.isArray(exception?.values))
    out.exception = {
      values: exception.values.slice(0, 5).map((v) => ({
        type: typeof v.type === 'string' ? redact(v.type) : undefined,
        value: typeof v.value === 'string' ? redact(v.value) : undefined,
        mechanism: v.mechanism,
        stacktrace: v.stacktrace,
      })),
    }

  const request = event.request as Json | undefined
  const path = pathOnly(request?.url)
  if (path) out.request = { url: path }

  const contexts = event.contexts as Json | undefined
  if (contexts) {
    const keep: Json = {}
    for (const k of ['browser', 'os', 'device', 'runtime'])
      if (contexts[k]) keep[k] = contexts[k]
    out.contexts = keep
  }

  // Page moves only, as paths: they show the steps before the error.
  const crumbs = event.breadcrumbs as { values?: Json[] } | Json[] | undefined
  const list = Array.isArray(crumbs) ? crumbs : crumbs?.values
  if (Array.isArray(list))
    out.breadcrumbs = list
      .filter((b) => b.category === 'navigation')
      .slice(-20)
      .map((b) => {
        const data = (b.data ?? {}) as Json
        return {
          category: 'navigation',
          timestamp: b.timestamp,
          data: { from: pathOnly(data.from), to: pathOnly(data.to) },
        }
      })

  return out
}

// A Sentry envelope: a header line, then pairs of item header and payload.
// Only "event" items pass; the header gets the real address.
export function rewriteEnvelope(body: string, dsn: string): string | null {
  const lines = body.split('\n')
  let header: Json
  try {
    header = JSON.parse(lines[0])
  } catch {
    return null
  }
  if (header.dsn !== PLACEHOLDER_DSN) return null
  const items: string[] = []
  for (let i = 1; i + 1 < lines.length; i += 2) {
    let item: Json
    let payload: Json
    try {
      item = JSON.parse(lines[i])
      if (item.type !== 'event') continue
      payload = JSON.parse(lines[i + 1])
    } catch {
      return null
    }
    const clean = JSON.stringify(scrubEvent(payload))
    items.push(
      JSON.stringify({
        type: 'event',
        length: new TextEncoder().encode(clean).length,
      }),
      clean
    )
  }
  if (!items.length) return null
  const head = { event_id: header.event_id, sent_at: header.sent_at, dsn }
  return [JSON.stringify(head), ...items].join('\n') + '\n'
}

async function forward(target: Dsn, envelope: string, fetcher: typeof fetch) {
  return fetcher(`https://${target.host}/api/${target.projectId}/envelope/`, {
    method: 'POST',
    headers: { 'content-type': 'application/x-sentry-envelope' },
    body: envelope,
  })
}

// POST /api/errors. The caller has checked the Access sign-in.
export async function handleErrorReport(
  request: Request,
  env: ErrorsEnv,
  fetcher: typeof fetch = fetch
): Promise<Response> {
  if (request.method !== 'POST') return new Response(null, { status: 405 })
  if (
    !env.CONSOLE_ORIGIN ||
    request.headers.get('origin') !== env.CONSOLE_ORIGIN
  )
    return new Response(null, { status: 403 })
  const length = Number(request.headers.get('content-length') ?? '0')
  if (!Number.isFinite(length) || length > MAX_REPORT)
    return new Response(null, { status: 413 })
  const target = parseDsn(env.SENTRY_DSN)
  if (!target) return new Response(null, { status: 204 })
  const body = await request.text()
  if (body.length > MAX_REPORT) return new Response(null, { status: 413 })
  const envelope = rewriteEnvelope(body, target.dsn)
  if (!envelope) return new Response(null, { status: 400 })
  const res = await forward(target, envelope, fetcher)
  return new Response(null, { status: res.ok ? 200 : 502 })
}

// One report for an error the Worker did not handle. The path only: no
// query, no headers, no body.
function workerEvent(
  error: unknown,
  path: string,
  now = Date.now()
): Json {
  const e = error instanceof Error ? error : new Error(String(error))
  return {
    event_id: crypto.randomUUID().replace(/-/g, ''),
    timestamp: now / 1000,
    platform: 'javascript',
    level: 'error',
    logger: 'worker',
    environment: 'production',
    tags: { side: 'worker' },
    exception: {
      values: [
        {
          type: redact(e.name),
          value: redact(e.message),
          stacktrace: e.stack
            ? {
                frames: e.stack
                  .split('\n')
                  .slice(1, 30)
                  .reverse()
                  .map((l) => ({ function: redact(l.trim()) })),
              }
            : undefined,
        },
      ],
    },
    request: { url: path },
  }
}

export async function reportWorkerError(
  error: unknown,
  path: string,
  env: ErrorsEnv,
  fetcher: typeof fetch = fetch
): Promise<void> {
  const target = parseDsn(env.SENTRY_DSN)
  if (!target) return
  const event = JSON.stringify(scrubEvent(workerEvent(error, path)))
  const envelope =
    [
      JSON.stringify({ dsn: target.dsn, sent_at: new Date().toISOString() }),
      JSON.stringify({
        type: 'event',
        length: new TextEncoder().encode(event).length,
      }),
      event,
    ].join('\n') + '\n'
  try {
    await forward(target, envelope, fetcher)
  } catch {
    // A failed report never changes the answer the person gets.
  }
}
