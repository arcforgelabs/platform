import { describe, expect, it } from 'vitest'
import {
  draftAgentName,
  readCustomize,
  type CustomizeContext,
} from './inventory'

// Only the relevant slice of the dd722eae examples. Reports are synthetic
// because connector v1 has no inventory or exact-agent profile method.
const now = 1800000000000
const org = { version: 1, accountId: 'c00001' } as const
const host = { computerId: 'b00001', gatewayId: 'gw-a', generation: 2 }
const main = {
  ...host,
  scope: 'agent',
  agentId: 'a1',
  upstreamAgentId: 'main',
} as const
const writer = {
  ...host,
  scope: 'agent',
  agentId: 'a2',
  upstreamAgentId: 'writer',
} as const
const access = {
  ...org,
  ...host,
  actorId: 'user-a',
  capabilities: ['discover', 'agent.open', 'agent.edit'],
  grantRevision: 'g1',
  expiresAt: now + 60000,
}
const inventory = { ...org, computer: host, agents: [main, writer] }
const plugin = {
  id: 'shared',
  bundled: true,
  enabled: true,
  status: 'loaded',
  restartRequired: false,
} as const
const skill = {
  id: 'private',
  origin: 'workspace',
  eligible: true,
  missingRequirements: 0,
} as const
const reports = {
  plugins: {
    ...org,
    target: { ...host, scope: 'gateway' as const },
    revision: 'p1',
    observedAt: now,
    data: [plugin],
  },
  skills: {
    ...org,
    target: writer,
    revision: 's1',
    observedAt: now,
    data: [skill],
  },
  profile: {
    ...org,
    target: writer,
    revision: 'r4',
    observedAt: now,
    data: { name: 'Writer' },
  },
}
const ctx: CustomizeContext = {
  ...org,
  actorId: access.actorId,
  enabled: true,
  now,
  access,
  inventory,
  reports,
}
const edit = {
  ...org,
  actorId: access.actorId,
  grantRevision: 'g1',
  target: writer,
  expectedRevision: 'r4',
  name: 'Editor',
}

describe('Customize', () => {
  it('shares the plugin list but clears agent data on a sibling switch', () => {
    expect(readCustomize(ctx, writer)).toMatchObject({
      ok: true,
      target: writer,
      plugins: { data: [plugin] },
      skills: { data: [skill] },
      canManagePlugins: false,
      canManageSkills: false,
      canPublish: false,
    })
    expect(readCustomize(ctx, main)).toMatchObject({
      ok: true,
      target: main,
      plugins: { data: [plugin] },
      skills: null,
      profile: null,
      canDraftName: false,
    })
    expect(draftAgentName(ctx, { ...edit, target: main })).toEqual({
      ok: false,
      code: 'unavailable',
    })
  })

  it('distinguishes unsupported, stale, and confirmed empty inventories', () => {
    expect(readCustomize({ ...ctx, enabled: undefined }, writer)).toEqual({
      ok: false,
      code: 'unavailable',
    })
    expect(readCustomize({ ...ctx, reports: {} }, writer)).toMatchObject({
      plugins: null,
      skills: null,
      canDraftName: false,
    })
    expect(
      readCustomize(
        {
          ...ctx,
          reports: {
            plugins: { ...reports.plugins, observedAt: now - 180000 },
            skills: { ...reports.skills, data: [] },
          },
        },
        writer
      )
    ).toMatchObject({
      plugins: { stale: true },
      skills: { stale: false, data: [] },
    })
  })

  it('withholds metadata on revocation, expiry, ambiguous and mismatched identities', () => {
    for (const override of [
      { access: { ...access, capabilities: [] } },
      { actorId: 'another' },
      { inventory: { ...inventory, accountId: 'c00002' } },
      {
        inventory: {
          ...inventory,
          agents: [writer, { ...main, upstreamAgentId: 'writer' }],
        },
      },
      {
        inventory: {
          ...inventory,
          agents: [writer, { ...writer, upstreamAgentId: 'other' }],
        },
      },
    ])
      expect(readCustomize({ ...ctx, ...override }, writer)).toEqual({
        ok: false,
        code: 'not_found',
      })
    expect(readCustomize(ctx, { ...writer, upstreamAgentId: 'main' })).toEqual({
      ok: false,
      code: 'not_found',
    })
    expect(readCustomize({ ...ctx, now: access.expiresAt }, writer)).toEqual({
      ok: false,
      code: 'expired',
    })
  })

  it('rejects foreign, rebuilt and incorrectly scoped reports independently', () => {
    const mismatched = {
      plugins: { ...reports.plugins, accountId: 'c00002' },
      skills: { ...reports.skills, target: { ...writer, generation: 1 } },
      profile: { ...reports.profile, target: { ...writer, gatewayId: 'gw-b' } },
    }
    expect(
      readCustomize({ ...ctx, reports: mismatched }, writer)
    ).toMatchObject({ ok: true, plugins: null, skills: null, profile: null })
  })

  it('binds only a validated name to the current actor, grant, agent and profile revision', () => {
    expect(draftAgentName(ctx, edit)).toEqual({
      ok: true,
      draft: {
        ...org,
        actorId: 'user-a',
        target: writer,
        grantRevision: 'g1',
        expectedRevision: 'r4',
        patch: { 'agent.name': 'Editor' },
      },
    })
    expect(draftAgentName(ctx, { ...edit, name: 'two\nlines' })).toEqual({
      ok: false,
      code: 'invalid',
    })
    expect(draftAgentName(ctx, { ...edit, expectedRevision: 's1' })).toEqual({
      ok: false,
      code: 'conflict',
      currentRevision: 'r4',
    })
    expect(
      draftAgentName(
        {
          ...ctx,
          access: { ...access, capabilities: ['discover', 'agent.open'] },
        },
        edit
      )
    ).toEqual({ ok: false, code: 'denied' })
    expect(
      draftAgentName(
        { ...ctx, access: { ...access, grantRevision: 'g2' } },
        edit
      )
    ).toEqual({ ok: false, code: 'denied' })
    expect(
      draftAgentName(
        {
          ...ctx,
          reports: {
            profile: { ...reports.profile, observedAt: now - 180000 },
          },
        },
        edit
      )
    ).toEqual({ ok: false, code: 'unavailable' })
  })
})
