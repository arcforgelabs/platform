import { describe, expect, it } from 'vitest'
import { AccessError } from './access'
import worker, { handleApi, type Env } from './index'
import type { AccountsDirectory } from './keycloak'

const kv = (value: string | null) =>
  ({ get: async () => value }) as unknown as KVNamespace
const env = (claws: string | null = null): Env => ({
  ASSETS: {} as Fetcher,
  CLAWS: kv(claws),
  ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
  ACCESS_AUD: 'aud',
})
const UID = '154503e8-c46d-48e2-80f3-a6e05ee4278b'
const signedIn = async () => ({
  email: 'sam@acme.example',
  name: 'sam',
  uid: UID,
  orgs: ['c7k2mq'],
})
const signedOut = async () => {
  throw new AccessError('no token')
}
const get = (path: string, method = 'GET') =>
  new Request(`https://console.example${path}`, { method })

describe('handleApi', () => {
  it('answers 401 when Access did not sign the request', async () => {
    const res = await handleApi(get('/api/me'), env(), { verify: signedOut })
    expect(res.status).toBe(401)
  })

  it('returns the signed-in person', async () => {
    const res = await handleApi(get('/api/me'), env(), { verify: signedIn })
    expect(await res.json()).toEqual({
      email: 'sam@acme.example',
      name: 'sam',
      uid: UID,
      secondStep: null,
      accountsUrl: null,
      staff: false,
      staffRole: null,
      accounts: [],
    })
    expect(res.headers.get('cache-control')).toBe('no-store')
  })

  it('says whether this sign-in used a second step', async () => {
    const me = async (amr: string[]) =>
      (
        (await (
          await handleApi(get('/api/me'), env(), {
            verify: async () => ({ ...(await signedIn()), amr }),
          })
        ).json()) as { secondStep: boolean | null }
      ).secondStep
    expect(await me(['pwd'])).toBe(false)
    expect(await me(['pwd', 'otp'])).toBe(true)
    expect(await me(['pwd', 'hwk'])).toBe(true)
  })

  it("returns only that person's claws", async () => {
    const claws = JSON.stringify([
      {
        name: 'acme',
        label: 'Acme',
        hostname: 'acme.arcforge.space',
        email_domains: ['acme.example'],
      },
      {
        name: 'other',
        label: 'Other',
        hostname: 'other.arcforge.space',
        emails: ['x@other.example'],
      },
    ])
    const res = await handleApi(get('/api/me/claws'), env(claws), {
      verify: signedIn,
    })
    const body = (await res.json()) as { claws: { name: string }[] }
    expect(body.claws.map((c) => c.name)).toEqual(['acme'])
  })

  it('adds the Arc Forge sign-in boxes the person is on', async () => {
    const claws = JSON.stringify([
      {
        name: 'c7k2mq',
        label: 'Main',
        hostname: 'c7k2mq.arcforge.space',
        account: 'c7k2mq',
      },
      {
        name: 'b23456',
        label: 'Sales',
        hostname: 'b23456.arcforge.space',
        account: 'c7k2mq',
      },
      {
        name: 'b99999',
        label: 'Elsewhere',
        hostname: 'b99999.arcforge.space',
        account: 'c9zzzz',
      },
    ])
    const directory = {
      accountsOf: async () => [{ id: 'c7k2mq', name: 'Acme', role: 'member' }],
      boxUsers: async (_account: string, box: string) =>
        box === 'b23456'
          ? [{ uid: UID, email: 'a@acme.example', level: 'operate' }]
          : [],
    } as unknown as AccountsDirectory
    const res = await handleApi(get('/api/me/claws'), env(claws), {
      verify: signedIn,
      directory,
    })
    const body = (await res.json()) as { claws: { name: string }[] }
    expect(body.claws.map((c) => c.name)).toEqual(['b23456'])
  })

  it('lists accounts with live roles from the directory', async () => {
    const directory = {
      accountsOf: async (uid: string) =>
        uid === UID ? [{ id: 'c7k2mq', name: 'Acme', role: 'owner' }] : [],
    } as unknown as AccountsDirectory
    const res = await handleApi(get('/api/me'), env(), {
      verify: signedIn,
      directory,
    })
    expect(((await res.json()) as { accounts: unknown }).accounts).toEqual([
      { id: 'c7k2mq', name: 'Acme', role: 'owner' },
    ])
  })

  it('marks a member of the Arc Forge account as staff and puts it first', async () => {
    const directory = {
      accountsOf: async () => [
        { id: 'c7k2mq', name: 'Acme', role: 'owner' },
        { id: 'c235hc', name: 'Arc Forge (c235hc)', role: 'member' },
      ],
      roleOf: async () => 'member',
      inGroup: async (_a: string, _u: string, path: string) =>
        path === 'staff/support',
    } as unknown as AccountsDirectory
    const me = async (STAFF_ACCOUNT_ID?: string) =>
      (await (
        await handleApi(
          get('/api/me'),
          { ...env(), STAFF_ACCOUNT_ID },
          {
            verify: signedIn,
            directory,
          }
        )
      ).json()) as {
        staff: boolean
        staffRole: string | null
        accounts: { id: string }[]
      }
    const staff = await me('c235hc')
    expect(staff.staff).toBe(true)
    expect(staff.staffRole).toBe('support')
    expect(staff.accounts.map((a) => a.id)).toEqual(['c235hc', 'c7k2mq'])
    const unset = await me()
    expect(unset.staff).toBe(false)
    expect(unset.staffRole).toBe(null)
    expect(unset.accounts.map((a) => a.id)).toEqual(['c7k2mq', 'c235hc'])
    expect((await me('c9zzzz')).staff).toBe(false)
  })

  const write = (init: RequestInit & { headers?: Record<string, string> }) =>
    new Request('https://console.example/api/accounts', {
      method: 'POST',
      body: '{}',
      ...init,
      headers: {
        origin: 'https://console.example',
        'content-type': 'application/json',
        ...init.headers,
      },
    })
  const consoleEnv = { ...env(), CONSOLE_ORIGIN: 'https://console.example' }

  it('refuses a write from another page', async () => {
    for (const origin of ['https://evil.example', ''])
      expect(
        (
          await handleApi(write({ headers: { origin } }), consoleEnv, {
            verify: signedIn,
          })
        ).status
      ).toBe(403)
  })

  it('refuses a write when the console origin is not set', async () => {
    const res = await handleApi(write({}), env(), { verify: signedIn })
    expect(res.status).toBe(403)
  })

  it('refuses a write that is not JSON or is too large', async () => {
    const form = write({
      headers: { 'content-type': 'application/x-www-form-urlencoded' },
    })
    expect(
      (await handleApi(form, consoleEnv, { verify: signedIn })).status
    ).toBe(415)
    const big = write({ headers: { 'content-length': String(9 * 1024) } })
    expect(
      (await handleApi(big, consoleEnv, { verify: signedIn })).status
    ).toBe(413)
  })

  it('refuses other methods', async () => {
    const res = await handleApi(write({ method: 'PATCH' }), consoleEnv, {
      verify: signedIn,
    })
    expect(res.status).toBe(405)
  })

  it('answers 404 to a good write no route owns', async () => {
    const res = await handleApi(write({}), consoleEnv, { verify: signedIn })
    expect(res.status).toBe(404)
  })

  it('answers 404 for an unknown route', async () => {
    const res = await handleApi(get('/api/nope'), env(), { verify: signedIn })
    expect(res.status).toBe(404)
  })
})

describe('fetch', () => {
  // A page from the asset store, as Cloudflare sends it: immutable headers.
  const assets = {
    fetch: async () => Response.redirect('https://console.example/', 302),
  } as unknown as Fetcher
  const page = async () => {
    const res = await worker.fetch(get('/claws'), { ...env(), ASSETS: assets })
    return res.headers
  }

  it('sends pages with headers that stop framing, outside scripts and referrers', async () => {
    const h = await page()
    expect(h.get('content-security-policy')).toContain("script-src 'self'")
    expect(h.get('content-security-policy')).toContain("frame-ancestors 'none'")
    expect(h.get('x-frame-options')).toBe('DENY')
    expect(h.get('referrer-policy')).toBe('no-referrer')
    expect(h.get('x-content-type-options')).toBe('nosniff')
  })
})

describe('embedded checkout document CSP', () => {
  it('uses one exact-origin policy across root, account, order reload and SPA entry documents', async () => {
    const asset = {
      fetch: async () =>
        new Response('<html>fixture</html>', {
          headers: { 'content-type': 'text/html' },
        }),
    } as unknown as Fetcher
    const policies = new Set<string>()
    for (const path of [
      '/',
      '/create-agent',
      '/purchase/order',
      '/accounts/c7k2mq/buy',
    ]) {
      const res = await worker.fetch(get(path), { ...env(), ASSETS: asset })
      const csp = res.headers.get('content-security-policy')!
      policies.add(csp)
      expect(csp).toContain('https://js.stripe.com')
      expect(csp).toContain('https://checkout.stripe.com')
      expect(csp).toContain("frame-ancestors 'none'")
      expect(csp).not.toContain('*')
      expect(csp).not.toContain('unsafe-eval')
      expect(res.headers.get('cache-control')).toBe('no-store')
    }
    expect(policies.size).toBe(1)
    const publicBuy = await worker.fetch(get('/buy'), {
      ...env(),
      ASSETS: asset,
    })
    const csp = publicBuy.headers.get('content-security-policy')!
    expect(csp).toContain('https://challenges.cloudflare.com')
    expect(csp.match(/(?:^|; )frame-src /g)).toHaveLength(1)
    expect(csp.match(/(?:^|; )connect-src /g)).toHaveLength(1)
    expect(csp).toContain('https://js.stripe.com')
  })
  it('rejects cross-site, non-JSON and oversized session writes before authentication or provider access', async () => {
    const base = { ...env(), CONSOLE_ORIGIN: 'https://console.example' }
    for (const [headers, status] of [
      [
        { origin: 'https://evil.example', 'content-type': 'application/json' },
        403,
      ],
      [
        { origin: 'https://console.example', 'content-type': 'text/plain' },
        415,
      ],
      [
        {
          origin: 'https://console.example',
          'content-type': 'application/json',
          'content-length': '9000',
        },
        413,
      ],
    ] as const) {
      const request = new Request(
        'https://console.example/api/orders/0b0e7d3c-1111-4222-8333-444455556666/session',
        { method: 'POST', headers, body: '{}' }
      )
      const res = await handleApi(request, base, {
        verify: async () => {
          throw new Error('must not authenticate rejected write')
        },
      })
      expect(res.status).toBe(status)
    }
  })
})
