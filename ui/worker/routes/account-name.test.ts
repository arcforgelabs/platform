import { describe, expect, it, vi } from 'vitest'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory, Role } from '../keycloak'

const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const USER = '33333333-3333-4333-8333-333333333333'
const ORIGIN = 'https://platform.example'
const roles: Record<string, Role> = {
  [OWNER]: 'owner',
  [ADMIN]: 'admin',
  [USER]: 'member',
}

const setup = () => {
  const renameAccount = vi.fn(async () => {})
  const dir = {
    roleOf: async (account: string, uid: string) =>
      account === 'c7k2mq' ? (roles[uid] ?? null) : null,
    inGroup: async () => false,
    accountsOf: async (uid: string) =>
      roles[uid] ? [{ id: 'c7k2mq', name: 'Eli', role: roles[uid] }] : [],
    renameAccount,
  } as unknown as AccountsDirectory
  const put = (
    uid: string,
    body: unknown,
    path = '/api/accounts/c7k2mq/name'
  ) => {
    const text = JSON.stringify(body)
    return handleApi(
      new Request(`${ORIGIN}${path}`, {
        method: 'PUT',
        body: text,
        headers: {
          origin: ORIGIN,
          'content-type': 'application/json',
          'content-length': String(text.length),
        },
      }),
      {
        ASSETS: {} as Fetcher,
        CLAWS: { get: async () => '[]' } as unknown as KVNamespace,
        ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
        ACCESS_AUD: 'aud',
        CONSOLE_ORIGIN: ORIGIN,
      } as unknown as Env,
      {
        verify: async () => ({
          email: 'x@example.test',
          name: 'x',
          uid,
          orgs: ['c7k2mq'],
        }),
        directory: dir,
      }
    )
  }
  return { put, renameAccount }
}

describe('PUT /api/accounts/:id/name', () => {
  it('lets the Owner or an Admin rename the organisation', async () => {
    const { put, renameAccount } = setup()
    const res = await put(OWNER, { name: '  Embark   Earthworks ' })
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({
      id: 'c7k2mq',
      name: 'Embark Earthworks',
    })
    expect((await put(ADMIN, { name: 'Acme Builders' })).status).toBe(200)
    expect(renameAccount.mock.calls).toEqual([
      ['c7k2mq', 'Embark Earthworks'],
      ['c7k2mq', 'Acme Builders'],
    ])
  })

  it('refuses a User, a bad name, and a person outside the organisation', async () => {
    const { put, renameAccount } = setup()
    expect([403, 404]).toContain((await put(USER, { name: 'Mine' })).status)
    expect((await put(OWNER, { name: '' })).status).toBe(400)
    expect((await put(OWNER, { name: 'x'.repeat(61) })).status).toBe(400)
    expect((await put(OWNER, { name: 'A', extra: 1 })).status).toBe(400)
    expect((await put(OWNER, { name: 'Acme (c9zzzz)' })).status).toBe(400)
    expect([403, 404]).toContain(
      (await put(OWNER, { name: 'Other' }, '/api/accounts/c9zzzz/name')).status
    )
    expect(renameAccount).not.toHaveBeenCalled()
  })

  it('keeps the staff rename for staff', async () => {
    const { put, renameAccount } = setup()
    expect([403, 404]).toContain(
      (
        await put(
          OWNER,
          { name: 'Embark Earthworks' },
          '/api/staff/high/accounts/c7k2mq/name'
        )
      ).status
    )
    expect(renameAccount).not.toHaveBeenCalled()
  })
})
