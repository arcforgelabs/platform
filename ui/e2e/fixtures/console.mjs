// Local console with isolated read receipts. Load Worker modules without deploying or contacting providers.
import { createServer } from 'vite'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { localChatwoot } from './chatwoot.mjs'

export async function openConsole(dataDir) {
  const root = fileURLToPath(new URL('../../', import.meta.url))
  const server = await createServer({
    root,
    configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  })
  const load = (name) => server.ssrLoadModule('/worker/' + name + '.ts')
  const { testPools } = await load('pg/test-pool')
  const { pgData } = await load('db')
  const { sessionActivity } = await load('account/session-activity')
  const routes = []
  for (const name of [
    'systems',
    'team',
    'tickets',
    'activity',
    'spend',
    'boxes',
    'support',
    'backups',
  ])
    routes.push(
      (await load('routes/' + name))[
        'handle' + name[0].toUpperCase() + name.slice(1)
      ]
    )
  const { shadowRoute } = await load('routes/billing')
  routes.push(
    shadowRoute((env) => {
      const lookup = async (kind, key) => {
        const row = await one(
          'select body from fixture.service where account=$1 and path=$2',
          env.BILLING_SHADOW.split(':')[1],
          kind + '/' + key
        )
        if (!row) throw Error('No provider record')
        return row.body
      }
      return {
        session: (id) => lookup('session', id),
        subscription: (id) => lookup('subscription', id),
        invoice: (id) => lookup('invoice', id),
        invoices: (id) => lookup('invoices', id),
        profile: (p) => lookup('profile', p.customer),
      }
    })
  )
  const pools = await testPools(dataDir)
  const { pg } = pools
  const rows = async (sql, ...values) => (await pg.query(sql, values)).rows
  const one = async (...args) => (await rows(...args))[0]
  if (!(await one("select to_regclass('fixture.org') as org")).org)
    await pg.exec(
      readFileSync(new URL('./console-seed.sql', import.meta.url), 'utf8')
    )
  const data = pgData(pools, async (id) =>
    (await rows('select id from fixture.agent where account=$1', id)).map(
      (a) => a.id
    )
  )
  const json = Response.json
  const missing = () => json({ error: 'Not found' }, { status: 404 })
  const desk = await localChatwoot(pg, load, data)
  async function read(url, mode, init) {
    if (
      init &&
      (init.method !== 'PUT' ||
        !/^\/api\/accounts\/c[a-z0-9]{5}\/tickets\/s[a-z0-9]{9}\/read$/.test(
          url.pathname
        ))
    )
      return missing()
    if (url.pathname.includes('/tickets')) await desk.reconcile()
    const path = url.pathname
    const viewer = await one(
      "select v.*,p.email,p.first,p.last,concat_ws(' ',p.first,p.last) as name from fixture.viewer v join fixture.person p using(uid) where mode=$1",
      mode
    )
    if (!viewer) return missing()
    const { uid, email, name, first, last, staff, pilot } = viewer
    const identity = { uid, email, name }
    const accounts = await rows(
      'select id,name,role,shadow from fixture.org join fixture.membership on id=account where uid=$1 and ($2::text is null or id=$2) and not $3 order by id desc',
      uid,
      viewer.only_org,
      viewer.unassigned
    )
    const team = async (id) =>
      rows(
        "select uid,email,concat_ws(' ',first,last) name,role from fixture.person join fixture.membership using(uid) where account=$1 and ($2=false or uid=$3)",
        id,
        mode === 'solo',
        uid
      )
    const all = await rows(
      "select a.* from fixture.agent a join fixture.membership m using(account) where account=any($1::text[]) and m.uid=$2 and (role<>'member' or $2=any(users)) order by id",
      accounts.map((a) => a.id),
      uid
    )
    const list = (id) => all.filter((a) => a.account === id)
    const provider = async (account, key) =>
      (
        await one(
          'select body from fixture.service where account is not distinct from $1 and path=$2',
          account,
          key
        )
      )?.body
    const group = async (account, path) =>
      (await provider(account, 'group/' + path)) ?? []
    const dir = {
      accountsOf: async (user) => (user === uid ? accounts : []),
      supportGrant: async (account, box) =>
        (
          await one(
            'select body from fixture.service where account=$1 and path=$2',
            account,
            'support/' + box
          )
        )?.body ?? null,
      roleOf: async (id, user) =>
        accounts.find((a) => a.id === id && uid === user)?.role,
      members: team,
      signinRule: async (account) =>
        (await provider(account, 'signinRule')) ?? 'none',
      invitations: async (account) =>
        (await provider(account, 'invitations')) ?? [],
      groupMemberIds: group,
      inGroup: async (account, user, path) =>
        (await group(account, path)).includes(user),
      boxUsers: async (id, box) =>
        (await team(id)).filter(
          (m) =>
            m.role === 'owner' ||
            list(id)
              .find((a) => a.id === box)
              ?.users.includes(m.uid)
        ),
    }
    const claws = {
      get: async (key) =>
        key === 'claws'
          ? JSON.stringify(
              all.map((a) => ({
                name: a.id,
                label: a.label,
                hostname: a.id + '.example.test',
                account: a.account,
                status: a.status,
              }))
            )
          : null,
    }
    const match = path.match(/^\/api\/accounts\/([^/]+)\/(.+)$/)
    const account = accounts.find((a) => a.id === match?.[1])
    if (match && !account) return missing()
    const resource = match?.[2],
      id = account?.id
    const ctx = {
      url,
      dir,
      identity,
      claws,
      data,
      chatwootClaims: desk.config,
      checkout: {
        BILLING_SHADOW: account?.shadow,
        BILLING_RATED_USAGE: 'enabled',
      },
    }
    if (account || path.startsWith('/api/claws/') || path === '/api/backups') {
      for (const route of routes) {
        const res = await route(new Request(url, init), ctx)
        if (res) return res
      }
    }
    if (path === '/api/session') return json({ uid })
    if (path === '/api/me') {
      const integrations = await rows(
        'select account,name,description from fixture.integration where account=any($1::text[])',
        accounts.map((a) => a.id)
      )
      return json({
        ...identity,
        firstName: first,
        accounts: accounts.map(({ id, name, role }) => ({ id, name, role })),
        staff,
        staffRole: staff ? 'admin' : null,
        pilotAccount: pilot ? viewer.only_org : undefined,
        accountsUrl: null,
        accountFeatures: Object.fromEntries(
          accounts.map((a) => [
            a.id,
            {
              integrations: integrations.filter((i) => i.account === a.id),
              preferences: true,
              activity: {
                agents: list(a.id).map((x) => ({ id: x.id, name: x.label })),
              },
            },
          ])
        ),
      })
    }
    if (path === '/api/me/account')
      return json({
        profile: { email, firstName: first, lastName: last },
        sessions: (await provider(null, 'sessions/' + uid)) ?? [],
        methods: (await provider(null, 'methods/' + uid)) ?? [],
        linked: (await provider(null, 'linked/' + uid)) ?? [],
      })
    if (path === '/api/me/claws')
      return json({
        claws: all.map((a) => ({
          name: a.id,
          label: a.label,
          account: a.account,
          url: 'https://' + a.id + '.example.test',
          status: a.status ?? undefined,
          connection: a.status === 'online' ? 'connected' : 'unknown',
          appearance: { style: 'lobster', palette: a.palette },
          checks: [
            {
              at: new Date().toISOString(),
              state: a.status === 'online' ? 'ok' : 'unknown',
            },
          ],
        })),
      })

    if (path.startsWith('/api/preview/clawhub-template')) {
      const key = path + (url.search ? '?' + url.searchParams.toString() : '')
      const row = await one(
        'select mime,data from fixture.catalog where path=$1',
        key
      )
      return row
        ? new Response(row.data, {
            headers: {
              'content-type': row.mime,
              'x-content-type-options': 'nosniff',
            },
          })
        : missing()
    }
    if (resource === 'preferences')
      return json({
        preferences: await rows(
          'select category,uid as "recipientId",account as "accountId",enabled,\'email\' as channel,xmin::text as "preferenceRevision" from fixture.preference where account=$1 and uid=$2',
          id,
          uid
        ),
      })

    if (resource === 'session-activity') {
      const route = sessionActivity({
        enabled: true,
        async read(accountId, actorId, from, until) {
          const members = await team(accountId)
          const observedAt = Date.now()
          const agents = list(accountId)
          const history = await rows(
            'select agent,at_ms,uid,status from fixture.session where agent=any($1::text[]) and at_ms>=$2 and at_ms<$3',
            agents.map((a) => a.id),
            from,
            until
          )
          return {
            observedAt,
            canSeeMember: (user) => members.some((m) => m.uid === user),
            sessions: history.map((r) => ({
              accountId,
              sessionId: r.agent + '-' + r.at_ms,
              target: {
                scope: 'agent',
                agentId: r.agent,
                upstreamAgentId: 'main',
                computerId: r.agent,
                gatewayId: r.agent,
                generation: 1,
              },
              actor: { kind: 'member', uid: r.uid },
              lastActivity: r.at_ms,
              retainedUntil: r.at_ms + 90 * 86400000,
              status: r.status,
              currentUntil: r.at_ms,
            })),
            scopeFor(target) {
              if (!agents.some((a) => a.id === target.agentId)) return null
              const revision = String(observedAt)
              return {
                access: {
                  ...target,
                  accountId,
                  actorId,
                  version: 1,
                  grantRevision: revision,
                  organisationRole: account.role,
                  expiresAt: observedAt + 60000,
                  capabilities: ['discover'],
                },
                inventory: {
                  accountId,
                  version: 1,
                  inventoryRevision: revision,
                  computer: target,
                  agents: [target],
                  pairedNodeIds: [],
                  observedAt,
                },
              }
            },
          }
        },
      })
      return route(new Request(url), ctx)
    }
    if (resource === 'agents' && pilot) {
      const agents = list(id).map((a) => ({
        agentId: a.id,
        upstreamAgentId: 'main',
        label: a.label,
        computerId: a.id,
        gatewayId: a.id,
        generation: 1,
        canOpen: true,
      }))
      return json({
        accountId: id,
        actorId: uid,
        grantRevision: id,
        expiresAt: Date.now() + 360000,
        customize: false,
        agents,
        machines: list(id).map((a) => ({
          target: {
            computerId: a.id,
            gatewayId: a.id,
            generation: 1,
            nodeId: null,
          },
          agents: [{ agentId: a.id, upstreamAgentId: a.label }],
          metrics: a.metrics,
          backup: {
            retentionDays: a.retention,
            lastSuccess: a.last_backup.getTime(),
          },
          desktop: null,
        })),
      })
    }
    if (
      resource === 'billing/funding' ||
      resource === 'billing/compute-estimate'
    ) {
      if (account.role !== 'owner') return missing()
      const row = await one(
        'select wallet,rate from fixture.funding where account=$1',
        id
      )
      const asOf = Date.now()
      if (resource === 'billing/compute-estimate')
        return row?.rate
          ? json({
              ...row.rate,
              accountId: id,
              asOf,
              expiresAt: asOf + 300000,
              state: 'quoted',
              unit: 'hour',
            })
          : missing()
      if (!row?.wallet) return missing()
      const w = row.wallet
      return json({
        ...w,
        accountId: id,
        asOf,
        expiresAt: asOf + 30000,
        state: 'verified',
        availableE8: w.prepaidE8 - w.heldE8 - w.settledNotPostedE8,
      })
    }
    if (path.startsWith('/api/staff/') && !staff) return missing()
    const service = await provider(id ?? null, resource ?? path)
    return service ? json(service) : missing()
  }
  // One embedded Postgres session. Keep role changes and RESET together.
  let tail = Promise.resolve()
  return {
    pg,
    data,
    close: async () => {
      await pg.close()
      await server.close()
    },
    read(url, mode = 'team', init) {
      const result = tail
        .then(() => read(url, mode, init))
        .catch((e) => {
          if (e.status) return json({ error: e.message }, { status: e.status })
          console.error(e)
          return json({ error: 'Unavailable' }, { status: 503 })
        })
      tail = result.then(() => {})
      return result
    },
  }
}
