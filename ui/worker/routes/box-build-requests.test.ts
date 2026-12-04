import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import { AccessError } from '../access'
import { d1Data } from '../db'
import { migratedD1 } from '../pg/d1-migrated'
import { handleRunner } from '../runner'
import { handleBoxBuildRequests } from './box-build-requests'
import type { RouteContext } from './context'

const path = '/api/staff/high/box-build-requests'
const listPath = '/api/staff/box-build-requests'
let store: Awaited<ReturnType<typeof migratedD1>>
beforeAll(async () => {
  store = await migratedD1('box-build-requests')
}, 60_000)
afterAll(async () => store?.dispose())
const input = {
  id: '99111111-1111-4111-8111-111111111111',
  account: 'cqrs00',
  recipient: '11111111-1111-4111-8111-111111111111',
  agent_name: 'Restore test',
}

function draft({ staff = 'owner', stepUp = true, recipient = 'owner' } = {}) {
  const ctx = {
    url: new URL('https://console.example' + path),
    identity: { uid: 'staff-user', stepUp },
    staffAccount: 'c235hc',
    data: d1Data(store.d1),
    dir: {
      inGroup: vi.fn(() => Promise.resolve(false)),
      roleOf: vi.fn((account: string) =>
        Promise.resolve(account === 'c235hc' ? staff : recipient)
      ),
      account: vi.fn(() => Promise.resolve({ id: input.account })),
    },
  }
  function submit(body: unknown = input) {
    return handleBoxBuildRequests(
      new Request(ctx.url, { method: 'POST', body: JSON.stringify(body) }),
      ctx as unknown as RouteContext
    )
  }
  function list() {
    const url = new URL('https://console.example' + listPath)
    return handleBoxBuildRequests(new Request(url), {
      ...ctx,
      url,
    } as unknown as RouteContext)
  }
  return { submit, list, ctx }
}

describe('Staff standard box requests', () => {
  it('records one request, deduplicates concurrent retries and does not touch checkout', async () => {
    const { submit, list } = draft()
    const responses = await Promise.all([submit(), submit()])
    expect(responses.map((r) => r?.status).sort()).toEqual([200, 201])
    const response = responses[0]
    expect(response?.headers.get('cache-control')).toBe('no-store')
    expect(await response?.json()).toEqual({
      ...input,
      status: 'awaiting_review',
      box_id: null,
      requested_by: 'staff-user',
      requested_at: expect.any(Number),
      plan: 'g6-standard-2',
    })
    expect((await submit({ ...input, agent_name: 'Different' }))?.status).toBe(
      409
    )
    const listing = (await (await list())?.json()) as { requests: unknown[] }
    expect(listing.requests).toEqual([
      expect.objectContaining({ ...input, status: 'awaiting_review' }),
    ])
    for (const table of ['checkout_orders', 'stripe_events'])
      expect(
        await store.d1
          .prepare(`SELECT COUNT(*) AS total FROM ${table}`)
          .first<number>('total')
      ).toBe(0)
  })

  it('binds just one slot through the runner API and never rolls ready back', async () => {
    const { submit, list } = draft()
    const id = crypto.randomUUID()
    expect((await submit({ ...input, id }))?.status).toBe(201)
    const { account, recipient, agent_name } = input
    const payload = {
      account,
      recipient,
      agent_name,
      box_id: 'b11111',
      status: 'building',
    }
    function report(update: Partial<typeof payload>, denied = false) {
      const body = JSON.stringify({ ...payload, ...update })
      return handleRunner(
        new Request(
          'https://console.example/api/runner/staff-box-builds/' + id,
          {
            method: 'POST',
            body,
            headers: {
              'content-type': 'application/json',
              'content-length': String(body.length),
            },
          }
        ),
        {
          CHECKOUT_DB: store.d1,
          ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
          RUNNER_ACCESS_AUD: 'runner-aud',
          RUNNER_CLIENT_ID: 'runner.access',
        },
        {
          verify: async () => {
            if (denied) throw new AccessError('bad identity')
          },
        }
      )
    }
    expect((await report({}, true)).status).toBe(403)
    expect((await report({ status: 'ready' })).status).toBe(409)
    expect((await report({ account: 'czed00' })).status).toBe(409)
    expect((await report({})).status).toBe(200)
    expect((await report({ box_id: 'b22222' })).status).toBe(409)
    expect((await report({ status: 'needs_attention' })).status).toBe(200)
    expect((await report({ status: 'ready' })).status).toBe(200)
    expect((await report({})).status).toBe(200)
    const listing = (await (await list())?.json()) as { requests: unknown[] }
    expect(listing.requests).toContainEqual(
      expect.objectContaining({ id, status: 'ready', box_id: 'b11111' })
    )
  })

  it.each([
    [{ staff: 'member' }, 404],
    [{ stepUp: false }, 403],
  ])(
    'denies access before looking up the customer (%j)',
    async (options, status) => {
      const { submit, ctx } = draft(options)
      await expect(submit()).rejects.toMatchObject({ status })
      expect(ctx.dir.account).not.toHaveBeenCalled()
    }
  )

  it('rejects a recipient who is not a current owner', async () => {
    const id = '99222222-2222-4222-8222-222222222222'
    expect(
      (await draft({ recipient: 'member' }).submit({ ...input, id }))?.status
    ).toBe(409)
    expect(
      await store.d1
        .prepare('SELECT id FROM staff_box_build_requests WHERE id = ?')
        .bind(id)
        .first()
    ).toBeNull()
  })

  it('rejects attempts to supply provisioning parameters', async () => {
    await expect(
      draft().submit({ ...input, plan: 'custom' })
    ).rejects.toMatchObject({ status: 400 })
  })
})
