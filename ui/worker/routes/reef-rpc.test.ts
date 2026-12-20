import { afterEach, beforeEach, expect, it } from 'vitest'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory } from '../keycloak'
import { migratedD1 } from '../pg/d1-migrated'
import { handleRunner } from '../runner'
import { runnerReef } from './reef-rpc'

let store: Awaited<ReturnType<typeof migratedD1>>
beforeEach(async () => {
  store = await migratedD1('reef')
}, 60000)
afterEach(async () => {
  await store?.dispose()
})
const owner = '11111111-1111-4111-8111-111111111111'
const staff = '22222222-2222-4222-8222-222222222222'
const origin = 'https://console.example'
const customer = '/api/claws/cw42km/diagnostics'
const desk = '/api/staff/reef-diagnostics'
let member = true
let group = 'staff/support'
const dir = {
  roleOf: async (a: string, u: string) =>
    a === 'cw42km' && u === owner
      ? 'owner'
      : a === 'c11111' && u === staff
        ? 'member'
        : null,
  verifiedMemberInAnyGroup: async (a: string, u: string, paths: string[]) =>
    member && a === 'c11111' && u === staff && paths.includes(group),
} as unknown as AccountsDirectory
const env = () =>
  ({
    ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
    ACCESS_AUD: 'aud',
    CONSOLE_ORIGIN: origin,
    RUNNER_ACCESS_AUD: 'runner',
    RUNNER_CLIENT_ID: 'runner.access',
    STAFF_ACCOUNT_ID: 'c11111',
    REEF_DIAGNOSTICS: 'cw42km',
    CHECKOUT_DB: store.d1,
    CLAWS: {
      get: async () =>
        JSON.stringify([
          { name: 'cw42km', account: 'cw42km', hostname: 'reef.example' },
        ]),
    },
  }) as unknown as Env
function req(path: string, method: string, payload?: unknown) {
  const body = JSON.stringify(payload)
  return new Request(origin + path, {
    method,
    body,
    headers: {
      origin,
      'content-type': 'application/json',
      'content-length': String(body?.length ?? 0),
    },
  })
}
function api(
  uid: string,
  path: string,
  method = 'GET',
  payload?: unknown,
  e = env()
) {
  return handleApi(req(path, method, payload), e, {
    verify: async () => ({
      uid,
      email: 'staff@example.test',
      name: 'Test',
      orgs: [],
    }),
    directory: dir,
  })
}
function runner(op: string, job?: unknown, value?: unknown) {
  const r = req('/api/runner/reef-diagnostics', 'POST', { op, job, value })
  const e = env()
  return handleRunner(r, e, {
    verify: async () => {},
    reef: (db) => runnerReef(r, db, e.CLAWS, dir, e.STAFF_ACCOUNT_ID),
  })
}
it.each(['staff/support', 'owners'])(
  'requires a grant and live Staff membership in %s, then consumes the exact request once',
  async (path) => {
    group = path
    expect(
      (
        await api(owner, customer, 'GET', undefined, {
          ...env(),
          REEF_DIAGNOSTICS: undefined,
        })
      ).status
    ).toBe(404)
    expect((await api(staff, customer, 'PUT', { version: null })).ok).toBe(
      false
    )
    expect((await api(owner, desk)).ok).toBe(false)
    expect((await api(staff, desk, 'POST', { version: null })).ok).toBe(false)
    expect((await api(owner, customer, 'PUT', { version: null })).status).toBe(
      200
    )
    const { version } = (await (await api(owner, customer)).json()) as {
      version: string
    }
    expect(
      (await api(staff, desk, 'POST', { version, method: 'config.get' })).ok
    ).toBe(false)
    group = 'admins'
    expect((await api(staff, desk, 'POST', { version })).status).toBe(404)
    group = path
    expect((await api(staff, desk, 'POST', { version })).status).toBe(200)
    const { job } = (await (await runner('next')).json()) as {
      job: Record<string, unknown>
    }
    expect(job.box).toBe('cw42km')
    expect((await runner('claim', { ...job, box: 'c22222' })).ok).toBe(false)
    expect(await (await runner('claim', job)).json()).toEqual({ claimed: true })
    expect(await (await runner('claim', job)).json()).toEqual({
      claimed: false,
    })
    expect((await runner('current', job)).ok).toBe(true)
    member = false
    expect((await runner('current', job)).ok).toBe(false)
    expect((await api(staff, desk)).ok).toBe(false)
    member = true
    const result = {
      state: path === 'owners' ? 'none_enabled' : 'connected',
      checkedAt: Date.now(),
    }
    expect((await runner('finish', job, result)).ok).toBe(false)
    expect((await runner('record', job, 'checked')).ok).toBe(true)
    expect(
      (await runner('finish', job, { ...result, raw: 'private' })).ok
    ).toBe(false)
    expect(
      (await runner('finish', job, { ...result, state: 'private' })).ok
    ).toBe(false)
    expect((await runner('finish', job, result)).ok).toBe(true)
    expect((await runner('finish', job, result)).ok).toBe(false)
    expect(await (await api(staff, desk)).json()).toMatchObject({ job: result })
    expect((await api(owner, customer, 'DELETE', { version })).ok).toBe(true)
    expect((await runner('current', job)).ok).toBe(false)
    expect((await api(staff, desk, 'POST', { version })).ok).toBe(false)
    expect(await (await api(staff, desk)).json()).toMatchObject({
      job: null,
      until: null,
    })
  }
)
