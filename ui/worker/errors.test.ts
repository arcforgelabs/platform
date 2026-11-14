import { describe, expect, it } from 'vitest'
import { AccessError } from './access'
import { PLACEHOLDER_DSN, reportWorkerError, rewriteEnvelope } from './errors'
import { handleApi, type Env } from './index'

const DSN = 'https://abc123@o1.ingest.us.sentry.io/4512'
const ORIGIN = 'https://platform.example'

const env = (dsn?: string): Env => ({
  ASSETS: {} as Fetcher,
  CLAWS: {} as KVNamespace,
  ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
  ACCESS_AUD: 'aud',
  CONSOLE_ORIGIN: ORIGIN,
  SENTRY_DSN: dsn,
})
const signedIn = async () => ({
  email: 'sam@acme.example',
  name: 'sam',
  uid: 'u1',
  orgs: [],
})
const signedOut = async () => {
  throw new AccessError('no token')
}

// A browser report as the Sentry SDK sends it, with the things that must
// never reach Sentry: a person's email, a query string, a user, a console
// line, a session item.
const event = {
  event_id: 'e1',
  platform: 'javascript',
  level: 'error',
  user: { email: 'sam@acme.example', ip_address: '203.0.113.9' },
  request: {
    url: 'https://platform.example/accounts/a1?invite=secret#x',
    headers: { Cookie: 'CF_Authorization=token' },
  },
  exception: {
    values: [{ type: 'Error', value: 'no account for jo@acme.example' }],
  },
  breadcrumbs: {
    values: [
      { category: 'console', message: 'jo@acme.example' },
      { category: 'navigation', data: { from: '/a?x=1', to: '/b?y=2' } },
    ],
  },
  extra: { body: 'card 4242' },
  contexts: { browser: { name: 'Firefox' }, state: { email: 'x' } },
}
const envelope = [
  JSON.stringify({
    event_id: 'e1',
    dsn: PLACEHOLDER_DSN,
    trace: { user_segment: 'x' },
  }),
  JSON.stringify({ type: 'event' }),
  JSON.stringify(event),
  JSON.stringify({ type: 'session' }),
  JSON.stringify({ sid: 's1', did: 'sam@acme.example' }),
].join('\n')

const post = (body: string, origin = ORIGIN) =>
  new Request(`${ORIGIN}/api/errors`, {
    method: 'POST',
    headers: { origin, 'content-type': 'text/plain;charset=UTF-8' },
    body,
  })

function recorder() {
  const sent: { url: string; body: string }[] = []
  const fetcher = (async (url: string, init: RequestInit) => {
    sent.push({ url, body: String(init.body) })
    return new Response(null, { status: 200 })
  }) as unknown as typeof fetch
  return { sent, fetcher }
}

describe('error reports', () => {
  it('forwards only the cleaned event, with the real address', async () => {
    const { sent, fetcher } = recorder()
    const res = await handleApi(post(envelope), env(DSN), {
      verify: signedIn,
      fetcher,
    })
    expect(res.status).toBe(200)
    expect(sent).toHaveLength(1)
    expect(sent[0].url).toBe(
      'https://o1.ingest.us.sentry.io/api/4512/envelope/'
    )
    const [head, item, payload, ...rest] = sent[0].body.trim().split('\n')
    expect(JSON.parse(head)).toEqual({ event_id: 'e1', dsn: DSN })
    expect(JSON.parse(item).type).toBe('event')
    expect(rest).toEqual([])
    const out = JSON.parse(payload)
    expect(out.user).toBeUndefined()
    expect(out.extra).toBeUndefined()
    expect(out.request).toEqual({ url: '/accounts/a1' })
    expect(out.exception.values[0].value).toBe('no account for [email]')
    expect(out.breadcrumbs).toEqual([
      { category: 'navigation', data: { from: '/a', to: '/b' } },
    ])
    expect(out.contexts).toEqual({ browser: { name: 'Firefox' } })
    expect(sent[0].body).not.toContain('acme.example')
    expect(sent[0].body).not.toContain('secret')
    expect(sent[0].body).not.toContain('4242')
  })

  it('sends nothing without SENTRY_DSN', async () => {
    const { sent, fetcher } = recorder()
    const res = await handleApi(post(envelope), env(), {
      verify: signedIn,
      fetcher,
    })
    expect(res.status).toBe(204)
    expect(sent).toHaveLength(0)
  })

  it('needs the Access sign-in and the console origin', async () => {
    const { sent, fetcher } = recorder()
    expect(
      (
        await handleApi(post(envelope), env(DSN), {
          verify: signedOut,
          fetcher,
        })
      ).status
    ).toBe(401)
    expect(
      (
        await handleApi(post(envelope, 'https://evil.example'), env(DSN), {
          verify: signedIn,
          fetcher,
        })
      ).status
    ).toBe(403)
    expect(sent).toHaveLength(0)
  })

  it('refuses a report with another address or no event', () => {
    expect(
      rewriteEnvelope(envelope.replace(PLACEHOLDER_DSN, DSN), DSN)
    ).toBeNull()
    expect(
      rewriteEnvelope(envelope.split('\n').slice(0, 1).join('\n'), DSN)
    ).toBeNull()
  })

  it('reports a Worker error by path only', async () => {
    const { sent, fetcher } = recorder()
    await reportWorkerError(
      new Error('boom for jo@acme.example'),
      '/api/me',
      env(DSN),
      fetcher
    )
    const payload = JSON.parse(sent[0].body.trim().split('\n')[2])
    expect(payload.exception.values[0]).toMatchObject({
      type: 'Error',
      value: 'boom for [email]',
    })
    expect(payload.request).toEqual({ url: '/api/me' })
    await reportWorkerError(new Error('x'), '/api/me', env(), fetcher)
    expect(sent).toHaveLength(1)
  })
})
