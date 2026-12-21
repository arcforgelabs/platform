import { expect, it } from 'vitest'
import { d1Data, pgData, type ConsoleData } from '../db'
import type { BoxLevel } from '../keycloak'
import { accessShadow, permits, type GrantSnapshot } from './access'
import { migratedD1 } from './d1-migrated'
import { testPools } from './test-pool'

// Revision 1 examples, local to this test. The planning branch is not a dependency.
const accountId = 'c00001'
const person = {
  uid: 'user-a',
  email: 'a@example.org',
  name: 'A',
  orgs: [accountId],
}
const host = {
  actorId: person.uid,
  accountId,
  computerId: 'b00001',
  gatewayId: 'gw-a',
  generation: 2,
}
const foreign = {
  actorId: person.uid,
  accountId: 'c00002',
  computerId: 'b00002',
  gatewayId: 'gw-b',
  generation: 1,
}

function setup() {
  const state = {
    member: true,
    blocked: false,
    eligible: true,
    legacy: 'administer' as BoxLevel | null,
  }
  const computer: GrantSnapshot['computers'][number] = {
    ...host,
    verifiedLevels: ['guest', 'viewer', 'operator', 'admin'],
    policy: [
      'discover',
      'agent.open',
      'agent.edit',
      'desktop.control',
      'desktop.audio',
    ],
    runtime: [
      'discover',
      'agent.open',
      'agent.edit',
      'gateway.edit',
      'desktop.control',
    ],
  }
  const snapshot: GrantSnapshot = {
    accountId,
    actorId: person.uid,
    grantRevision: 'g1',
    expiresAt: Date.now() + 60000,
    assignment: { mode: 'restricted', byComputer: { b00001: 'admin' } },
    computers: [
      computer,
      { ...computer, ...foreign },
      { ...computer, computerId: 'b00003', gatewayId: 'gw-c' },
    ],
  }
  const directory = {
    membershipsOf: async () =>
      state.member ? [{ id: accountId, name: 'A' }] : [],
    members: async () => [{ ...person, role: 'owner' as const }],
    boxUsers: async () =>
      state.legacy ? [{ ...person, level: state.legacy }] : [],

    memberGroupPaths: async () =>
      new Set([
        '/boxes/b00001/administer',
        ...(state.blocked ? ['/boxes/b00001/blocked'] : []),
      ]),
    verifiedMemberInAnyGroup: async (
      _account: string,
      _actor: string,
      paths: readonly string[]
    ) => state.eligible && paths.includes('boxes/b00001/administer'),
  }
  const source = { directory, load: async () => snapshot }
  return {
    state,
    snapshot,
    source,
    shadow: accessShadow({ ...source, enabled: true }),
  }
}

it('compares effective grants without promoting unsupported operations or levels', async () => {
  const { source, state, snapshot, shadow } = setup()
  await expect(
    accessShadow(source).visible(person, accountId)
  ).rejects.toMatchObject({ status: 404 })
  const rows = await shadow.compare(person, accountId)
  expect(
    rows.map(({ legacy, baseline, proposed }) => [legacy, baseline, proposed])
  ).toEqual([
    ['administer', 'admin', 'admin'],
    ['administer', 'admin', 'none'],
  ])
  const grants = await shadow.visible(person, accountId)
  expect(grants).toHaveLength(1)
  expect(grants[0].capabilities).toEqual([
    'discover',
    'agent.open',
    'agent.edit',
  ])
  for (const upstreamAgentId of ['main', 'writer']) {
    const agent = { ...host, upstreamAgentId }
    expect(permits(grants[0], agent, 'agent.open')).toBe(true)
  }
  expect(permits(grants[0], foreign, 'agent.open')).toBe(false)
  expect(permits(grants[0], { ...host, generation: 1 }, 'agent.open')).toBe(
    false
  )
  expect(await shadow.recheck(person, grants[0], 'billing.manage')).toBe(false)
  state.legacy = 'operate'
  expect(await shadow.recheck(person, grants[0], 'agent.edit')).toBe(false)
  snapshot.assignment = { mode: 'all', defaultLevel: 'viewer' }
  expect(
    (await shadow.visible(person, accountId)).map((a) => a.computerId)
  ).toEqual(['b00001', 'b00003'])
  snapshot.computers = [{ ...snapshot.computers[0], verifiedLevels: [] }]
  expect(await shadow.visible(person, accountId)).toEqual([])
})

it('binds both agent IDs and rejects ambiguous inventory, hidden hosts and mid-discovery revocation', async () => {
  const { shadow, snapshot } = setup()
  const writer = {
    ...host,
    scope: 'agent' as const,
    agentId: 'second',
    upstreamAgentId: 'writer',
  }
  const main = { ...writer, agentId: 'first', upstreamAgentId: 'main' }
  const row = {
    version: 1 as const,
    accountId,
    computer: host,
    agents: [main, writer],
    inventoryRevision: 'i1',
  }
  let rows = [row],
    reads = 0
  const read = (target = writer, revision = 'g1') =>
    shadow.agent(
      person,
      accountId,
      target,
      'agent.open',
      async () => {
        reads++
        return rows
      },
      revision
    )
  const hidden = { status: 404 }
  await expect(read({ ...writer, computerId: 'b00003' })).rejects.toMatchObject(
    hidden
  )
  await expect(read({ ...writer, generation: 3 })).rejects.toMatchObject(hidden)
  await expect(read(writer, 'old')).rejects.toMatchObject(hidden)
  expect(reads).toBe(0)
  for (const target of [main, writer])
    expect((await read(target)).target.agentId).toBe(target.agentId)
  await expect(
    read({ ...writer, upstreamAgentId: 'main' })
  ).rejects.toMatchObject(hidden)
  rows = [row, row]
  await expect(read()).rejects.toMatchObject(hidden)
  rows = [{ ...row, agents: [main, writer, { ...writer, agentId: 'third' }] }]
  await expect(read()).rejects.toMatchObject(hidden)
  await expect(
    shadow.agent(
      person,
      accountId,
      writer,
      'agent.edit',
      async () => {
        snapshot.grantRevision = 'g2'
        return [row]
      },
      'g1'
    )
  ).rejects.toMatchObject(hidden)
})

it('rechecks the actor, membership, block, expiry and revision for queued work', async () => {
  const { state, snapshot, shadow } = setup()
  const [grant] = await shadow.visible(person, accountId)
  const check = () => shadow.recheck(person, grant, 'agent.edit')
  expect(await check()).toBe(true)
  expect(
    await shadow.recheck({ ...person, uid: 'user-b' }, grant, 'agent.edit')
  ).toBe(false)
  // Explicit directory groups can survive loss of verified membership.
  state.eligible = false
  expect(await check()).toBe(false)
  state.eligible = true
  state.blocked = true
  expect(await check()).toBe(false)
  state.blocked = false
  state.legacy = null
  expect(await check()).toBe(false)
  state.legacy = 'administer'
  snapshot.grantRevision = 'g2'
  expect(await check()).toBe(false)
  snapshot.grantRevision = 'g1'
  snapshot.expiresAt = Date.now()
  expect(await check()).toBe(false)
  snapshot.expiresAt = Date.now() + 60000
  state.member = false
  expect(await check()).toBe(false)
})

it('returns the same scoped labels on migrated D1 and Postgres, including zero computers', async () => {
  const pools = await testPools()
  const made = await migratedD1('access-shadow')
  try {
    const stores: ConsoleData[] = [
      d1Data(made.d1),
      pgData(pools, async () => ['b00001', 'b00003']),
    ]
    for (const db of stores) {
      // The mismatched account row even has a grant in the local inventory.
      const { shadow, snapshot, state } = setup()
      snapshot.computers = [
        ...snapshot.computers,
        { ...snapshot.computers[0], computerId: 'b00004', gatewayId: 'gw-d' },
      ]
      snapshot.assignment = {
        mode: 'restricted',
        byComputer: { b00001: 'admin', b00004: 'admin' },
      }
      await db
        .system()
        .prepare(
          `INSERT INTO agent_appearance (account_id, box_id, palette, label) VALUES
         ('c00001','b00001','p','Visible'),('c00002','b00002','p','Foreign'),
         ('c00001','b00003','p','Restricted'),('c00002','b00004','p','Mismatch')`
        )
        .run()
      const read = () => shadow.labels(db, person, accountId)
      expect(await read()).toEqual([{ box_id: 'b00001', label: 'Visible' }])
      await expect(
        shadow.labels(db, person, foreign.accountId)
      ).rejects.toMatchObject({ status: 404 })
      await expect(
        shadow.labels(
          {
            async forAccount(id) {
              snapshot.grantRevision = 'g2'
              return db.forAccount(id)
            },
          },
          person,
          accountId
        )
      ).rejects.toMatchObject({ status: 404 })
      snapshot.assignment = { mode: 'restricted', byComputer: {} }
      expect(await read()).toEqual([])
      state.member = false
      await expect(read()).rejects.toMatchObject({ status: 404 })
    }
  } finally {
    await made.dispose()
    await pools.pg.close()
  }
}, 60000)
