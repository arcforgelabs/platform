import { afterEach, describe, expect, it, vi } from 'vitest'
import { directoryFrom } from './keycloak'

const env = {
  KEYCLOAK_ADMIN_ORIGIN: 'https://admin.example',
  KEYCLOAK_ISSUER: 'https://accounts.example/realms/arcforge',
  KEYCLOAK_CLIENT_ID: 'console',
  KEYCLOAK_CLIENT_SECRET: 'fixture-secret',
  KEYCLOAK_ACCESS_CLIENT_ID: 'fixture-id',
  KEYCLOAK_ACCESS_CLIENT_SECRET: 'fixture-access',
}

afterEach(() => vi.unstubAllGlobals())

describe('directoryFrom with the default fetch', () => {
  it('calls the global fetch plainly, as the Workers runtime requires', async () => {
    // The Workers runtime throws "Illegal invocation" when fetch runs with
    // another object as `this` (CONSOLE-1). This stub does the same.
    const seen: string[] = []
    vi.stubGlobal('fetch', function (this: unknown, input: RequestInfo | URL) {
      if (this !== undefined && this !== globalThis)
        throw new TypeError('Illegal invocation')
      seen.push(String(input))
      return Promise.resolve(
        String(input).endsWith('/token')
          ? Response.json({ access_token: 't', expires_in: 60 })
          : Response.json([])
      )
    })
    const dir = directoryFrom(env)
    expect(dir).not.toBeNull()
    await dir!.accountsOf('00000000-0000-0000-0000-000000000000')
    expect(seen[0]).toBe(`${env.KEYCLOAK_ISSUER}/protocol/openid-connect/token`)
  })
})

describe('account names', () => {
  it('shows the name the customer typed, without the account ID that Keycloak needs', async () => {
    const uid = '00000000-0000-0000-0000-000000000001'
    vi.stubGlobal('fetch', (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/token'))
        return Promise.resolve(
          Response.json({ access_token: 't', expires_in: 60 })
        )
      if (url.includes(`/members/${uid}/organizations`))
        return Promise.resolve(
          Response.json([
            { id: 'o1', alias: 'c235hc', name: 'Arc Forge (c235hc)' },
            { id: 'o2', alias: 'c7k2mq', name: 'Acme (c235hc)' },
          ])
        )
      if (url.includes('/groups'))
        return Promise.resolve(
          Response.json([{ id: 'g', name: 'owners', path: '/owners' }])
        )
      return Promise.resolve(Response.json([]))
    })
    const accounts = await directoryFrom(env)!.accountsOf(uid)
    expect(accounts.map((a) => a.name).sort()).toEqual([
      'Acme (c235hc)',
      'Arc Forge',
    ])
  })
})
