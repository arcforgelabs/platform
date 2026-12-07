import { afterAll, beforeAll, expect, it } from 'vitest'
import { HttpError } from '../authz'
import { d1Data } from '../db'
import type { AccountsDirectory } from '../keycloak'
import { migratedD1 } from '../pg/d1-migrated'
import { handleAddresses } from './addresses'
import type { RouteContext } from './context'

let database: Awaited<ReturnType<typeof migratedD1>>
beforeAll(async () => {
  database = await migratedD1('box-addresses')
}, 60000)
afterAll(async () => database?.dispose())

const boxes = [
  { name: 'cqrs00', account: 'cqrs00', address_pilot: true },
  { name: 'cphn00', account: 'cphn00', address_pilot: true },
  { name: 'cnqt00', account: 'cnqt00', address_pilot: false },
]
let published: string | undefined

async function request(
  account: string,
  path: string,
  method = 'GET',
  name?: string,
  stepped = false
) {
  const url = new URL(path, 'https://platform.example')
  const dir = {
    roleOf: async (target: string, uid: string) =>
      uid === target ? 'owner' : uid === 'member' ? 'member' : null,
    inGroup: async () => false,
  } as unknown as AccountsDirectory
  const ctx: RouteContext = {
    url,
    identity: {
      uid: account,
      email: 'fixture@example.test',
      name: 'Fixture',
      orgs: [account],
      ...(stepped
        ? { stepUp: true, amr: ['hwk'], authTime: Date.now() / 1000 }
        : {}),
    },
    dir,
    data: d1Data(database.d1),
    staffAccount: 'staff0',
    claws: {
      get: async () =>
        JSON.stringify(
          boxes.map((b) => ({
            ...b,
            hostname: `${b.name}.arcforge.space`,
            address_alias: b.name === 'cqrs00' ? published : undefined,
          }))
        ),
    } as unknown as KVNamespace,
  }
  return (await handleAddresses(
    new Request(url, {
      method,
      body: name === undefined ? undefined : JSON.stringify({ name }),
    }),
    ctx
  ))!
}

const alias = (box: string) => `/api/claws/${box}/address`
const list = '/api/staff/box-address-requests'
const verify = '/api/staff/high/box-address-requests/cqrs00'

it('denies users without a pilot box or permission', async () => {
  for (const [who, box, status] of [
    ['cnqt00', 'cnqt00', 404],
    ['member', 'cqrs00', 403],
    ['cphn00', 'cqrs00', 404],
  ] as const)
    await expect(request(who, alias(box))).rejects.toMatchObject({ status })
  await expect(request('cqrs00', list)).rejects.toBeInstanceOf(HttpError)
})

it('reserves one name globally and hides the link until staff verifies the deployed alias', async () => {
  const a = alias('cqrs00')
  expect((await request('cqrs00', a)).status).toBe(200)
  await expect(request('cqrs00', a, 'POST', 'console')).rejects.toMatchObject({
    status: 400,
  })
  expect((await request('cqrs00', a, 'POST', ' Agent-Maple ')).status).toBe(200)
  expect(
    (await request('cphn00', alias('cphn00'), 'POST', 'agent-maple')).status
  ).toBe(409)
  expect(
    await (await request('cqrs00', a, 'POST', 'agent-maple')).json()
  ).toEqual({
    permanentUrl: 'https://cqrs00.arcforge.space/',
    request: { name: 'agent-maple', url: null },
  })
  expect((await request('cqrs00', a, 'POST', 'agent-other')).status).toBe(409)
  expect(await (await request('staff0', list)).json()).toMatchObject({
    requests: [{ name: 'agent-maple', box_id: 'cqrs00' }],
  })
  await expect(
    request('staff0', verify, 'PUT', 'agent-maple')
  ).rejects.toMatchObject({ status: 403 })
  expect(
    (await request('staff0', verify, 'PUT', 'agent-maple', true)).status
  ).toBe(409)
  published = 'agent-maple'
  expect(await (await request('cqrs00', a)).json()).toMatchObject({
    request: { url: null },
  })
  expect(
    (await request('staff0', verify, 'PUT', 'agent-maple', true)).status
  ).toBe(200)
  expect(await (await request('cqrs00', a)).json()).toMatchObject({
    request: { url: 'https://agent-maple.arcforge.space/' },
  })
  published = undefined
  expect(await (await request('cqrs00', a)).json()).toMatchObject({
    request: { url: null },
  })
})

it('holds a declined name but lets the box request another', async () => {
  const b = alias('cphn00')
  const decline = '/api/staff/high/box-address-requests/cphn00'
  expect((await request('cphn00', b, 'POST', 'agent-first')).status).toBe(200)
  expect(
    (await request('staff0', decline, 'DELETE', 'agent-first', true)).status
  ).toBe(200)
  expect((await request('cphn00', b, 'POST', 'agent-first')).status).toBe(409)
  expect((await request('cphn00', b, 'POST', 'agent-next')).status).toBe(200)
})
