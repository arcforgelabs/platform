import { it, expect, vi } from 'vitest'
import { consoleData } from './data'
import { handleApi, type Env } from './index'
import { accepted, agreement, recordAgreement } from './legal'
import { migratedD1 } from './pg/d1-migrated'

it('ties each receipt to the signed-in subject and published wording, even on retry', async () => {
  const { d1, dispose } = await migratedD1('legal')
  try {
    const db = consoleData({ CHECKOUT_DB: d1 })!.system()
    const env = {
      CHECKOUT_DB: d1,
      CONSOLE_SIGNIN: 'on',
      KEYCLOAK_ISSUER: 'https://example.org',
      KEYCLOAK_CLIENT_SECRET: 'test-only',
      LEGAL_RELEASE: agreement.terms + '.' + agreement.use,
    } as Env
    const get = (path: string) =>
      handleApi(new Request('https://console.example' + path), env, {
        verify: async () => ({
          email: 'a@example.org',
          name: 'Alice',
          uid: 'alice',
          orgs: [],
        }),
        directory: null,
      })
    expect(await (await get('/api/me')).json()).toMatchObject({
      legal: { uid: 'alice', ...agreement },
    })
    expect((await get('/api/accounts')).status).toBe(428)
    expect((await get('/api/staff/unmatched')).status).not.toBe(428)
    const submit = (change: Record<string, unknown> = {}) =>
      recordAgreement(
        new Request('https://example.org/api/me/legal', {
          method: 'POST',
          body: JSON.stringify({
            ...agreement,
            issuer: 'realm',
            uid: 'alice',
            agree: true,
            ...change,
          }),
        }),
        db,
        'realm',
        'alice',
        async () => new Response('<main id="main">\nchanged</main>')
      )
    for (const change of [
      { agree: false },
      { uid: 'bob' },
      { terms: 'old' },
      { termsVersion: '2026.12.2' },
      { useVersion: '2026.12.2' },
      { issuer: 'other' },
      { use: 'old' },
      { statement: 'different' },
    ])
      expect((await submit(change)).status).toBe(409)
    expect((await submit()).status).toBe(503)
    expect(await accepted(db, 'realm', 'alice')).toBe(false)
    const hashes = [agreement.terms, agreement.use, agreement.privacy]
    const digest = vi
      .spyOn(crypto.subtle, 'digest')
      .mockImplementation(
        async () => Uint8Array.from(Buffer.from(hashes.shift()!, 'hex')).buffer
      )
    try {
      for (let n = 0; n < 2; n++) {
        expect((await submit()).status).toBe(200)
        hashes.push(agreement.terms, agreement.use, agreement.privacy)
      }
    } finally {
      digest.mockRestore()
    }
    expect(await accepted(db, 'realm', 'alice')).toBe(true)
    expect(await accepted(db, 'other', 'alice')).toBe(false)
    expect(await accepted(db, 'realm', 'bob')).toBe(false)
    expect(
      (await db.prepare('SELECT statement FROM legal_acceptances').all())
        .results
    ).toEqual([{ statement: agreement.statement }])
  } finally {
    await dispose()
  }
}, 60000)
