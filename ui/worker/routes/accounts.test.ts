import { describe, expect, it } from 'vitest'
import { HttpError } from '../authz'
import { Rejection } from '../checkout'
import type { AccountsDirectory, Role } from '../keycloak'
import {
  MAX_OWNED,
  accountName,
  accountsRoute,
  handleAccounts,
  type OrdersPort,
} from './accounts'
import type { RouteContext } from './context'

// An in-memory directory with the parts this route uses. It keeps the
// contract of keycloak.ts: create is safe to repeat.
function fakeDirectory({ pending = false } = {}) {
  const accounts: { id: string; name: string; members: Map<string, Role> }[] =
    []
  const made: string[] = []
  let n = 0
  const dir = {
    async roleOf(id: string, uid: string) {
      return accounts.find((a) => a.id === id)?.members.get(uid) ?? null
    },
    async accountsOf(uid: string) {
      return accounts
        .filter((a) => a.members.has(uid))
        .map((a) => ({ id: a.id, name: a.name, role: a.members.get(uid)! }))
    },
    async createAccount(uid: string, name: string) {
      if (pending && made.length) return { id: made[0], name, pending: true }
      const id = `c${'abcde'.slice(0, 4)}${'fghjk'[n++]}`
      made.push(id)
      if (!pending)
        accounts.push({ id, name, members: new Map([[uid, 'owner']]) })
      return { id, name, pending }
    },
  } as unknown as AccountsDirectory
  return { dir, accounts, made }
}

const ORDER = '0b0e7d3c-1111-4222-8333-444455556666'
function fakeOrders(paid: string[] = []) {
  const created: unknown[] = []
  const orders: OrdersPort = {
    paidAccounts: async (ids) => new Set(ids.filter((id) => paid.includes(id))),
    products: async () => [{ sku: 'personal', label: 'Personal' }],
    async create(input) {
      created.push(input)
      return { order_id: ORDER, url: 'https://checkout.stripe.com/c/x' }
    },
    async status(_accountId, orderId) {
      if (orderId !== ORDER) throw new Rejection(404, 'Order not found')
      return { status: 'pending' }
    },
  }
  return { orders, created }
}

const identity = {
  email: 'sam@acme.example',
  name: 'sam',
  uid: 'u-1',
  orgs: [],
}

// As index.ts calls a route and maps its errors.
async function call(
  dir: AccountsDirectory | null,
  orders: OrdersPort,
  path: string,
  method = 'POST',
  body?: unknown
) {
  const url = new URL(`https://platform.example${path}`)
  const ctx: RouteContext = { url, identity, dir, claws: {} as KVNamespace }
  const request = new Request(url, {
    method,
    headers: { 'content-type': 'application/json' },
    body: method === 'GET' ? undefined : JSON.stringify(body),
  })
  try {
    return await accountsRoute(() => orders)(request, ctx)
  } catch (e) {
    if (e instanceof HttpError)
      return Response.json({ error: e.message }, { status: e.status })
    throw e
  }
}

describe('POST /api/accounts', () => {
  it('makes an account with the caller as owner', async () => {
    const { dir, accounts } = fakeDirectory()
    const res = await call(dir, fakeOrders().orders, '/api/accounts', 'POST', {
      name: ' Acme  Pty ',
    })
    expect(res?.status).toBe(201)
    expect(await res?.json()).toEqual({
      id: 'cabcdf',
      name: 'Acme Pty',
      role: 'owner',
    })
    expect(accounts[0].members.get('u-1')).toBe('owner')
    expect(res?.headers.get('cache-control')).toBe('no-store')
  })

  it('answers 202 pending while Keycloak waits for the email link, and a repeat makes no second account', async () => {
    const { dir, made } = fakeDirectory({ pending: true })
    for (let i = 0; i < 2; i++) {
      const res = await call(
        dir,
        fakeOrders().orders,
        '/api/accounts',
        'POST',
        {
          name: 'Acme',
        }
      )
      expect(res?.status).toBe(202)
      expect(await res?.json()).toEqual({
        id: 'cabcdf',
        name: 'Acme',
        role: 'owner',
        pending: true,
      })
    }
    expect(made).toHaveLength(1)
  })

  it('returns the same account when the same create is repeated', async () => {
    const { dir, accounts } = fakeDirectory()
    const { orders } = fakeOrders()
    await call(dir, orders, '/api/accounts', 'POST', { name: 'Acme' })
    const again = await call(dir, orders, '/api/accounts', 'POST', {
      name: 'Acme',
    })
    expect(again?.status).toBe(200)
    expect(accounts).toHaveLength(1)
  })

  it('allows only one account with no paid box', async () => {
    const { dir } = fakeDirectory()
    const { orders } = fakeOrders()
    await call(dir, orders, '/api/accounts', 'POST', { name: 'First' })
    const res = await call(dir, orders, '/api/accounts', 'POST', {
      name: 'Second',
    })
    expect(res?.status).toBe(409)
  })

  it('allows new accounts once the others have a paid box, up to the limit', async () => {
    const { dir, accounts } = fakeDirectory()
    const { orders } = fakeOrders([
      'cabcdf',
      'cabcdg',
      'cabcdh',
      'cabcdj',
      'cabcdk',
    ])
    for (let i = 1; i <= MAX_OWNED; i++)
      expect(
        (await call(dir, orders, '/api/accounts', 'POST', { name: `A ${i}` }))
          ?.status
      ).toBe(201)
    const res = await call(dir, orders, '/api/accounts', 'POST', {
      name: 'More',
    })
    expect(res?.status).toBe(409)
    expect(accounts).toHaveLength(MAX_OWNED)
  })

  it('does not count accounts the caller only belongs to', async () => {
    const { dir, accounts } = fakeDirectory()
    accounts.push({
      id: 'czzzzz',
      name: 'Team',
      members: new Map([['u-1', 'member']]),
    })
    const res = await call(dir, fakeOrders().orders, '/api/accounts', 'POST', {
      name: 'Mine',
    })
    expect(res?.status).toBe(201)
  })

  it.each([
    [{}],
    [{ name: '' }],
    [{ name: 'x'.repeat(61) }],
    [{ name: '<script>' }],
    [{ name: '-dash' }],
    [{ name: 'Acme', id: 'cabcdf' }],
    [['Acme']],
  ])('refuses %j', async (input) => {
    const { dir, accounts } = fakeDirectory()
    const res = await call(
      dir,
      fakeOrders().orders,
      '/api/accounts',
      'POST',
      input
    )
    expect(res?.status).toBe(400)
    expect(accounts).toHaveLength(0)
  })

  it('answers 404 "not connected" without the Keycloak directory', async () => {
    const res = await call(null, fakeOrders().orders, '/api/accounts', 'POST', {
      name: 'Acme',
    })
    expect(res?.status).toBe(404)
    expect(await res?.json()).toEqual({ error: 'not connected' })
  })

  it('answers 405 for another method, and leaves other paths alone', async () => {
    const { dir } = fakeDirectory()
    const { orders } = fakeOrders()
    expect((await call(dir, orders, '/api/accounts', 'GET'))?.status).toBe(405)
    expect(await call(dir, orders, '/api/team', 'GET')).toBeNull()
  })
})

describe('orders bound to an account', () => {
  function withRole(role: Role) {
    const d = fakeDirectory()
    d.accounts.push({
      id: 'c7k2mq',
      name: 'Acme',
      members: new Map([['u-1', role]]),
    })
    return { ...d, ...fakeOrders() }
  }
  const buy = { sku: 'personal', agent_name: ' Acme helper ' }

  it('lets the Owner list products and buy, bound to the account and the buyer', async () => {
    const { dir, orders, created } = withRole('owner')
    const list = await call(dir, orders, '/api/accounts/c7k2mq/orders', 'GET')
    expect(await list?.json()).toEqual({
      products: [{ sku: 'personal', label: 'Personal' }],
    })
    const res = await call(
      dir,
      orders,
      '/api/accounts/c7k2mq/orders',
      'POST',
      buy
    )
    expect(res?.status).toBe(201)
    expect(await res?.json()).toEqual({
      order_id: ORDER,
      url: 'https://checkout.stripe.com/c/x',
    })
    expect(created).toEqual([
      {
        accountId: 'c7k2mq',
        uid: 'u-1',
        sku: 'personal',
        agentName: 'Acme helper',
      },
    ])
  })

  it.each(['admin', 'member'] as Role[])(
    'refuses a %s with 403',
    async (role) => {
      const { dir, orders, created } = withRole(role)
      for (const method of ['GET', 'POST'])
        expect(
          (await call(dir, orders, '/api/accounts/c7k2mq/orders', method, buy))
            ?.status
        ).toBe(403)
      expect(created).toHaveLength(0)
    }
  )

  it('answers 404 for an account the caller is not in', async () => {
    const { dir, orders, created } = withRole('owner')
    for (const path of [
      '/api/accounts/czzzzz/orders',
      '/api/accounts/not-an-id/orders',
    ])
      expect((await call(dir, orders, path, 'POST', buy))?.status).toBe(404)
    expect(
      (await call(dir, orders, `/api/accounts/czzzzz/orders/${ORDER}`, 'GET'))
        ?.status
    ).toBe(404)
    expect(created).toHaveLength(0)
  })

  it.each([
    [{ sku: 'personal' }],
    [{ sku: 'personal', agent_name: 'bad;name' }],
    [{ sku: 'personal', agent_name: 'x'.repeat(41) }],
    [{ agent_name: 'Acme' }],
    [{ sku: 'personal', agent_name: 'Acme', price_id: 'price_x' }],
  ])('refuses %j', async (input) => {
    const { dir, orders, created } = withRole('owner')
    const res = await call(
      dir,
      orders,
      '/api/accounts/c7k2mq/orders',
      'POST',
      input
    )
    expect(res?.status).toBe(400)
    expect(created).toHaveLength(0)
  })

  it('shows any member the status of the account order', async () => {
    const { dir, orders } = withRole('member')
    const res = await call(
      dir,
      orders,
      `/api/accounts/c7k2mq/orders/${ORDER}`,
      'GET'
    )
    expect(await res?.json()).toEqual({ status: 'pending' })
  })

  it('passes on a checkout refusal', async () => {
    const { dir, orders } = withRole('owner')
    orders.create = async () => {
      throw new Rejection(503, 'Test checkout is not configured')
    }
    const res = await call(
      dir,
      orders,
      '/api/accounts/c7k2mq/orders',
      'POST',
      buy
    )
    expect(res?.status).toBe(503)
  })
})

describe('handleAccounts with no checkout bindings', () => {
  it('fails closed with 503 when the Owner tries to buy', async () => {
    const d = fakeDirectory()
    d.accounts.push({
      id: 'c7k2mq',
      name: 'Acme',
      members: new Map([['u-1', 'owner']]),
    })
    const url = new URL('https://platform.example/api/accounts/c7k2mq/orders')
    const res = await handleAccounts(new Request(url), {
      url,
      identity,
      dir: d.dir,
      claws: {} as KVNamespace,
    })
    expect(res?.status).toBe(503)
  })
})

describe('accountName', () => {
  it('keeps letters of any language and plain punctuation', () => {
    expect(accountName('Café Zoë & Co.')).toBe('Café Zoë & Co.')
    expect(accountName('株式会社')).toBe('株式会社')
    expect(accountName(42)).toBeNull()
  })
})
