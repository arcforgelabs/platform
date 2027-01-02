import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { expect, it, vi } from 'vitest'
import { consoleData } from '../data'
import { handleBilling } from '../routes/billing'
import type { RouteContext } from '../routes/context'
import { handleWalletSettings } from '../routes/grants'
import { handleSpend } from '../routes/spend'
import { handleRunner } from '../runner'
import { configureWallet } from './shared-wallet'

it('changes assignments without bindings, fences stale writers and isolates owners', async () => {
  const mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'proof',
          modules: true,
          script: 'export default {fetch(){return new Response("")}}',
          d1Databases: { DB: 'proof' },
        },
      ],
    })
  )
  try {
    const raw = (await mf.getD1Database(
      'DB',
      'proof'
    )) as unknown as D1Database & { alterTestSchema?: unknown }
    for (const file of [
      '0003_account_audit',
      '0048_billing',
      '0057_wallet_views',
    ])
      if (!raw.alterTestSchema)
        await raw.batch(
          readFileSync(
            import.meta.dirname + '/../migrations/' + file + '.sql',
            'utf8'
          )
            .replace(/^--.*$/gm, '')
            .split(';')
            .filter((s) => s.trim())
            .map((s) => raw.prepare(s))
        )
    const env = {
      CHECKOUT_DB: raw,
      ACCESS_TEAM_DOMAIN: 'team.example',
      RUNNER_CLIENT_ID: 'runner',
      RUNNER_ACCESS_AUD: 'test',
    }
    const data = consoleData(env)!
    const db = data.system()
    const a = {
      accountId: 'c00001',
      walletId: crypto.randomUUID(),
      revision: 1,
    }
    const b = { ...a, accountId: 'c00002', walletId: crypto.randomUUID() }
    const config = { ...a, enabled: true, monthlyLimitE8: null }
    const read = (id: string, kind = 'funding', role = 'owner') => {
      const url = new URL(
        'https://platform.example/api/accounts/' + id + '/billing/' + kind
      )
      const ctx = {
        url,
        data,
        checkout: env,
        identity: { uid: 'test' },
        dir: { roleOf: async () => role },
      } as unknown as RouteContext
      return (kind === 'statement' ? handleBilling : handleSpend)(
        new Request(url),
        ctx
      )
    }
    const send = (input: object, action = 'snapshot') => {
      const body = JSON.stringify(input)
      return handleRunner(
        new Request('https://platform.example/api/runner/wallet/' + action, {
          method: 'POST',
          headers: {
            'content-type': 'application/json',
            'content-length': String(body.length),
          },
          body,
        }),
        env,
        { verify: async () => {} }
      )
    }
    const now = Date.now() - 100
    const snap = {
      ...a,
      currency: 'AUD',
      asOf: now,
      expiresAt: now + 30000,
      prepaidE8: 100,
      heldE8: 60,
      settledNotPostedE8: 10,
      postedE8: 0,
      usage: [[Math.floor(now / 86400000), 'ai', 10, 0]],
    }
    expect((await send(snap)).status).toBe(409)
    const staff = (stepUp: boolean, role = 'owner', high = true) => {
      const url = new URL(
        'https://platform.example/api/staff/' +
          (high ? 'high/' : '') +
          'accounts/' +
          a.accountId +
          '/wallet'
      )
      return handleWalletSettings(
        new Request(
          url,
          high ? { method: 'PUT', body: JSON.stringify(config) } : {}
        ),
        {
          url,
          data,
          checkout: env,
          staffAccount: 'c00009',
          identity: { uid: 'operator', stepUp },
          dir: {
            roleOf: async () => role,
            inGroup: async () => true,
            account: async () => ({ id: a.accountId }),
          },
        } as unknown as RouteContext
      )
    }
    await expect(staff(false)).rejects.toMatchObject({ status: 403 })
    await expect(staff(true, 'member')).rejects.toMatchObject({ status: 403 })
    expect((await staff(true))?.status).toBe(200)
    expect((await staff(true))?.status).toBe(409)
    expect(await (await staff(false, 'owner', false))?.json()).toMatchObject({
      settings: config,
      enforced: false,
    })
    expect(
      await (
        await send({ accountId: a.accountId, walletId: a.walletId }, 'revision')
      ).json()
    ).toEqual({ revision: 1 })
    await expect(
      configureWallet(db, { ...config, accountId: b.accountId }, 'operator')
    ).rejects.toThrow()
    await configureWallet(db, { ...config, ...b }, 'operator')
    expect((await read(a.accountId))?.status).toBe(503)
    await expect(read(a.accountId, 'funding', 'member')).rejects.toMatchObject({
      status: 403,
    })
    expect((await send({ ...snap, accountId: b.accountId })).status).toBe(409)
    expect((await send({ ...snap, heldE8: 91 })).status).toBe(400)
    for (let i = 0; i < 2; i++) expect((await send(snap)).status).toBe(200)
    expect((await send({ ...snap, heldE8: 61 })).status).toBe(409)
    expect(
      (await send({ ...snap, asOf: now - 1, expiresAt: now + 29999 })).status
    ).toBe(409)
    expect((await send({ ...snap, ...b, heldE8: 90 })).status).toBe(200)
    expect(await (await read(b.accountId))?.json()).toMatchObject({
      accountId: b.accountId,
      availableE8: 0,
    })
    expect(await (await read(a.accountId))?.json()).toMatchObject({
      accountId: a.accountId,
      availableE8: 30,
    })
    expect(await (await read(a.accountId, 'usage'))?.json()).toMatchObject({
      accountId: a.accountId,
      days: [{ pending: true }],
    })
    expect(await (await read(a.accountId, 'statement'))?.json()).toMatchObject({
      state: 'wallet',
    })
    await configureWallet(
      db,
      { ...config, revision: 2, monthlyLimitE8: 20 },
      'operator'
    )
    expect((await read(a.accountId))?.status).toBe(503)
    expect((await send(snap)).status).toBe(409)
    expect((await send({ ...snap, revision: 2 })).status).toBe(200)
    await expect(configureWallet(db, config, 'operator')).rejects.toThrow()
    await configureWallet(
      db,
      { ...config, revision: 3, enabled: false },
      'operator'
    )
    await expect(read(a.accountId)).rejects.toMatchObject({ status: 404 })
    expect((await send({ ...snap, revision: 3 })).status).toBe(409)
    const corrected = { ...config, walletId: crypto.randomUUID(), revision: 4 }
    await configureWallet(db, corrected, 'operator')
    expect((await send({ ...snap, revision: 4 })).status).toBe(409)
    expect(
      (await send({ ...snap, walletId: corrected.walletId, revision: 4 }))
        .status
    ).toBe(200)
    expect(
      (
        await send({
          ...snap,
          ...b,
          older: [Math.floor((now + 1) / 86400000) - 127, 0, 1],
          postedE8: 1,
          asOf: now + 1,
        })
      ).status
    ).toBe(200)
    expect((await read(b.accountId, 'usage'))?.status).toBe(200)
    expect((await read(b.accountId, 'usage?range=all'))?.status).toBe(503)
    expect(await (await read(b.accountId))?.json()).toMatchObject({
      availableE8: 30,
    })
    vi.spyOn(Date, 'now').mockReturnValue(now + 30000)
    expect((await read(b.accountId))?.status).toBe(503)
  } finally {
    vi.restoreAllMocks()
    await mf.dispose()
  }
})
