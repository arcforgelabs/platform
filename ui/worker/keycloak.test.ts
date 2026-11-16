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
    vi.stubGlobal(
      'fetch',
      function (this: unknown, input: RequestInfo | URL) {
        if (this !== undefined && this !== globalThis)
          throw new TypeError('Illegal invocation')
        seen.push(String(input))
        return Promise.resolve(
          String(input).endsWith('/token')
            ? Response.json({ access_token: 't', expires_in: 60 })
            : Response.json([])
        )
      }
    )
    const dir = directoryFrom(env)
    expect(dir).not.toBeNull()
    await dir!.accountsOf('00000000-0000-0000-0000-000000000000')
    expect(seen[0]).toBe(`${env.KEYCLOAK_ISSUER}/protocol/openid-connect/token`)
  })
})
