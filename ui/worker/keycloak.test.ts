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

describe('box user lists', () => {
  it('makes both box groups, so the gateway can read the list', async () => {
    const uid = '00000000-0000-0000-0000-000000000001'
    const groups = new Map<string, string>()
    const puts: string[] = []
    vi.stubGlobal(
      'fetch',
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        const method = init?.method ?? 'GET'
        if (url.endsWith('/token'))
          return Response.json({ access_token: 't', expires_in: 60 })
        if (url.includes('?q=alias'))
          return Response.json([
            { id: 'o1', alias: 'c0test', name: 'Golden Test (c0test)' },
          ])
        if (url.includes(`/members/${uid}/groups`)) return Response.json([])
        const byPath = url.split('/groups/group-by-path/')[1]
        if (byPath) {
          const id = groups.get(byPath)
          return id
            ? Response.json({
                id,
                name: byPath.split('/').pop(),
                path: `/${byPath}`,
              })
            : new Response(null, { status: 404 })
        }
        if (method === 'POST' && url.includes('/groups')) {
          const name = JSON.parse(String(init?.body)).name as string
          const parent = url.match(/groups\/([^/]+)\/children/)?.[1]
          const parentPath = [...groups].find(([, id]) => id === parent)?.[0]
          const path = parentPath ? `${parentPath}/${name}` : name
          groups.set(path, `g${groups.size}`)
          return new Response(null, { status: 201 })
        }
        if (method === 'PUT') {
          puts.push(url.split('/organizations/o1')[1])
          return new Response(null, { status: 204 })
        }
        return Response.json([])
      }
    )
    await directoryFrom(env)!.setBoxUser('c0test', 'c0test', uid, 'administer')
    expect([...groups.keys()].sort()).toEqual([
      'boxes',
      'boxes/c0test',
      'boxes/c0test/administer',
      'boxes/c0test/operate',
    ])
    expect(puts).toEqual([
      `/groups/${groups.get('boxes/c0test/administer')}/members/${uid}`,
    ])
  })
})
