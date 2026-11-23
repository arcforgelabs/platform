import { describe, expect, it } from 'vitest'
import { boxStatuses } from './box-status'

const read = JSON.stringify({
  url: 'https://prometheus.example.grafana.net/api/prom',
  user: '123',
  token: 'glc_test',
})

// A Grafana stand-in: the "now" query (probe_success) and the "seen" query
// (up over a day) each answer with their own boxes.
function grafana(now: Record<string, string>, seen: Record<string, string>) {
  const asked: string[] = []
  const fetcher = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    asked.push(url.pathname)
    expect(new Headers(init?.headers).get('authorization')).toBe(
      `Basic ${btoa('123:glc_test')}`
    )
    const q = url.searchParams.get('query') ?? ''
    const rows = q.includes('probe_success') ? now : seen
    return Response.json({
      status: 'success',
      data: {
        result: Object.entries(rows).map(([box, v]) => ({
          metric: { box },
          value: [0, v],
        })),
      },
    })
  }) as typeof fetch
  return { fetcher, asked }
}

describe('boxStatuses', () => {
  it('is online when the Gateway answers, offline when it stopped, and unknown when it never reported', async () => {
    const g = grafana({ b1: '1', b2: '0' }, { b1: '1', b2: '1', b3: '1' })
    const out = await boxStatuses(
      { BOX_STATUS_READ: read },
      ['b1', 'b2', 'b3', 'b4'],
      g.fetcher
    )
    expect(Object.fromEntries(out)).toEqual({
      b1: 'online',
      b2: 'offline',
      b3: 'offline',
    })
    expect(g.asked).toEqual([
      '/api/prom/api/v1/query',
      '/api/prom/api/v1/query',
    ])
  })

  it('gives no status without a token or when Grafana fails, never a false offline', async () => {
    const g = grafana({ b1: '1' }, { b1: '1' })
    expect((await boxStatuses({}, ['b1'], g.fetcher)).size).toBe(0)
    expect(g.asked).toEqual([])

    const failing = (async () =>
      new Response('no', { status: 503 })) as typeof fetch
    expect(
      (await boxStatuses({ BOX_STATUS_READ: read }, ['b1'], failing)).size
    ).toBe(0)
  })

  it('refuses a read value that is not a Grafana query base', async () => {
    const g = grafana({ b1: '1' }, { b1: '1' })
    const bad = JSON.stringify({
      url: 'http://evil.test',
      user: 'u',
      token: 't',
    })
    expect(
      (await boxStatuses({ BOX_STATUS_READ: bad }, ['b1'], g.fetcher)).size
    ).toBe(0)
    expect(g.asked).toEqual([])
  })
})
