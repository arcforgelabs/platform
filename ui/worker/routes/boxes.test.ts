import { describe, expect, it } from 'vitest'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory, BoxLevel, BoxUser, Role } from '../keycloak'

const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const USER = '33333333-3333-4333-8333-333333333333'
const OTHER = '44444444-4444-4444-8444-444444444444'
const OUTSIDER = '55555555-5555-4555-8555-555555555555'
const ORIGIN = 'https://platform.example'

const records = [
  {
    name: 'cqrs00',
    account: 'cqrs00',
    label: 'Quarry',
    hostname: 'cqrs00.arcforge.space',
  },
  {
    name: 'b4x9tz',
    account: 'cqrs00',
    label: 'Sales',
    hostname: 'b4x9tz.arcforge.space',
  },
  {
    name: 'bzzz00',
    account: 'czed00',
    label: 'Zed',
    hostname: 'bzzz00.arcforge.space',
  },
  // A version 1 email_code record: no account, never an account box.
  {
    name: 'cacme0',
    label: 'Acme',
    hostname: 'cacme0.arcforge.space',
    emails: ['ann@acme.example'],
  },
]

function fakeDir() {
  const roles: Record<string, Role> = {
    [OWNER]: 'owner',
    [ADMIN]: 'admin',
    [USER]: 'member',
    [OTHER]: 'member',
  }
  const boxes: Record<string, BoxUser[]> = {
    cqrs00: [{ uid: USER, email: 'user@quarry.example', level: 'operate' }],
    b4x9tz: [
      { uid: OTHER, email: 'other@quarry.example', level: 'administer' },
    ],
  }
  const calls: unknown[] = []
  const dir = {
    roleOf: async (account: string, uid: string) =>
      account === 'cqrs00' ? (roles[uid] ?? null) : null,
    boxUsers: async (_a: string, box: string) => boxes[box] ?? [],
    setBoxUser: async (
      account: string,
      box: string,
      uid: string,
      level: BoxLevel | null
    ) => {
      calls.push([account, box, uid, level])
    },
  } as unknown as AccountsDirectory
  return { dir, calls }
}

const env = (sent: unknown[] = []): Env =>
  ({
    ASSETS: {} as Fetcher,
    CLAWS: {
      get: async () => JSON.stringify(records),
    } as unknown as KVNamespace,
    ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
    ACCESS_AUD: 'aud',
    CONSOLE_ORIGIN: ORIGIN,
    PROVISIONING_QUEUE: { send: async (m: unknown) => void sent.push(m) },
  }) as unknown as Env

const as = (uid: string) => async () => ({
  email: 'x@quarry.example',
  name: 'x',
  uid,
  orgs: ['cqrs00'],
})

const call = (
  uid: string,
  path: string,
  method = 'GET',
  body?: unknown,
  e = env()
) => {
  const { dir, calls } = fakeDir()
  const init: RequestInit = { method, headers: { origin: ORIGIN } }
  if (body !== undefined) {
    const text = JSON.stringify(body)
    init.body = text
    init.headers = {
      origin: ORIGIN,
      'content-type': 'application/json',
      'content-length': String(text.length),
    }
  }
  return handleApi(new Request(`${ORIGIN}${path}`, init), e, {
    verify: as(uid),
    directory: dir,
  }).then((res) => ({ res, calls }))
}

describe('box routes', () => {
  it('Owners and Admins see every box of the account with its users', async () => {
    for (const uid of [OWNER, ADMIN]) {
      const { res } = await call(uid, '/api/accounts/cqrs00/boxes')
      expect(res.status).toBe(200)
      const { boxes } = (await res.json()) as {
        boxes: { id: string; users?: BoxUser[] }[]
      }
      expect(boxes.map((b) => b.id)).toEqual(['cqrs00', 'b4x9tz'])
      expect(boxes[0].users).toEqual([
        { uid: USER, email: 'user@quarry.example', level: 'operate' },
      ])
    }
  })

  it('a User sees only the boxes they are on, with no user lists', async () => {
    const { res } = await call(USER, '/api/accounts/cqrs00/boxes')
    expect(await res.json()).toEqual({
      boxes: [
        {
          id: 'cqrs00',
          label: 'Quarry',
          url: 'https://cqrs00.arcforge.space/',
        },
      ],
    })
  })

  it('an outsider gets 404 on every box route of the account', async () => {
    for (const [path, method, body] of [
      ['/api/accounts/cqrs00/boxes', 'GET', undefined],
      [
        `/api/accounts/cqrs00/boxes/b4x9tz/users/${USER}`,
        'PUT',
        { level: 'operate' },
      ],
      [`/api/accounts/cqrs00/boxes/b4x9tz/users/${USER}`, 'DELETE', undefined],
    ] as const) {
      const { res, calls } = await call(OUTSIDER, path, method, body)
      expect(res.status, `${method} ${path}`).toBe(404)
      expect(calls).toEqual([])
    }
  })

  it('a User may not change box users', async () => {
    const { res, calls } = await call(
      USER,
      `/api/accounts/cqrs00/boxes/b4x9tz/users/${USER}`,
      'PUT',
      { level: 'administer' }
    )
    expect(res.status).toBe(403)
    expect(calls).toEqual([])
  })

  it('an Admin adds a person to a box (also themselves) and the job gets a hint', async () => {
    const sent: unknown[] = []
    const { res, calls } = await call(
      ADMIN,
      `/api/accounts/cqrs00/boxes/b4x9tz/users/${ADMIN}`,
      'PUT',
      { level: 'operate' },
      env(sent)
    )
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({
      box: 'b4x9tz',
      uid: ADMIN,
      level: 'operate',
      applied: false,
    })
    expect(calls).toEqual([['cqrs00', 'b4x9tz', ADMIN, 'operate']])
    expect(sent).toEqual([
      expect.objectContaining({
        schema_version: 1,
        source: 'console',
        kind: 'box.users',
        account_id: 'cqrs00',
        box_id: 'b4x9tz',
      }),
    ])
  })

  it('DELETE removes a person from a box, with an audit row', async () => {
    const rows: unknown[][] = []
    const db = {
      prepare: () => ({
        bind: (...v: unknown[]) => ({ run: async () => void rows.push(v) }),
      }),
    }
    const { res, calls } = await call(
      OWNER,
      `/api/accounts/cqrs00/boxes/cqrs00/users/${USER}`,
      'DELETE',
      undefined,
      { ...env(), CHECKOUT_DB: db } as unknown as Env
    )
    expect(res.status).toBe(200)
    expect(calls).toEqual([['cqrs00', 'cqrs00', USER, null]])
    expect(rows).toEqual([
      [
        'cqrs00',
        OWNER,
        'box.user.remove',
        `cqrs00/${USER}`,
        expect.any(Number),
      ],
    ])
  })

  it("refuses another account's box, a version 1 box and a bad level", async () => {
    for (const [box, body, status] of [
      ['bzzz00', { level: 'operate' }, 404],
      ['cacme0', { level: 'operate' }, 404],
      ['b4x9tz', { level: 'owner' }, 400],
      ['b4x9tz', { level: 'operate', extra: 1 }, 400],
    ] as const) {
      const { res, calls } = await call(
        OWNER,
        `/api/accounts/cqrs00/boxes/${box}/users/${USER}`,
        'PUT',
        body
      )
      expect(res.status, box).toBe(status)
      expect(calls).toEqual([])
    }
  })

  it('answers 404 not connected until the Keycloak bindings exist', async () => {
    const res = await handleApi(
      new Request(`${ORIGIN}/api/accounts/cqrs00/boxes`),
      env(),
      {
        verify: as(OWNER),
        directory: null,
      }
    )
    expect(res.status).toBe(404)
    expect(await res.json()).toEqual({ error: 'not connected' })
  })
})
