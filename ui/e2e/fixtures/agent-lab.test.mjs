import { createServer } from 'vite'
import assert from 'node:assert/strict'
import { generateKeyPairSync } from 'node:crypto'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { signedInventory } from '../../../extensions/connector/src/signed-inventory.ts'
import { createAgentLab } from './agent-lab.mjs'

test('preview profile changes use account grants, wanted and confirmed gateway reports', async (t) => {
  const server = await createServer({
    root: fileURLToPath(new URL('../../', import.meta.url)),
    configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  })
  t.after(() => server.close())
  const load = (name) => server.ssrLoadModule('/worker/' + name + '.ts')
  const pools = await (await load('pg/test-pool')).testPools()
  const pg = pools.pg
  t.after(() => pg.close())
  const data = (await load('db')).pgData(pools, async () => [
    'bbc123',
    'bef456',
    'bnv789',
  ])
  const account = 'c7k2mq'
  const rows = [
    { account, id: 'bbc123', host: 'bbc123', label: 'Scout' },
    { account, id: 'bnv789', host: 'bef456', label: 'Nova' },
  ]
  const current = {
    bbc123: {
      revision: '1',
      name: 'Scout',
      url: 'http://127.0.0.1:18951/chat/main',
    },
    bnv789: {
      revision: '2',
      name: 'Nova',
      url: 'http://127.0.0.1:18952/chat/bnv789',
    },
  }
  let conflict = false
  const keys = new Map(
    ['bbc123', 'bef456'].map((host) => [host, generateKeyPairSync('ed25519')])
  )
  let tamper
  const client = async ({
    agent,
    binding,
    query,
    method,
    approved,
    launch,
    pin,
  }) => {
    if (launch && agent === 'bst234')
      return {
        url: 'http://127.0.0.1:18953/chat?session=agent:main:main#bootstrapToken=fixture&gatewayUrl=ws://127.0.0.1:18953',
      }
    if (launch)
      return {
        url: 'http://127.0.0.1:18952/chat?session=agent:bnv789:main#bootstrapToken=fixture&gatewayUrl=ws://127.0.0.1:18952',
      }
    if (!agent) return current
    const host = rows.find((r) => r.id === agent).host
    const pair = keys.get(host)
    if (pin) return { publicKey: pair.publicKey.export({ format: 'jwk' }).x }
    assert.equal(binding.computerId, host)
    const upstreamAgentId = agent === host ? 'main' : agent
    const authority = {
      ...binding,
      expiresAt: Date.now() + 90000,
      online: true,
      capabilities: ['discover', 'agent.edit', 'agent.open'],
      agents: [{ agentId: agent, upstreamAgentId }],
    }
    const entries = () => ({
      [upstreamAgentId]: {
        name: current[agent].name,
        identity: { avatar: current[agent].avatar },
      },
    })
    const connector = signedInventory(
      {
        current: () => authority,
        now: Date.now,
        snapshot: async (kind) => ({
          observedAt: Date.now(),
          revision: current[agent].revision,
          value:
            kind === 'agents.list'
              ? { agents: [{ id: upstreamAgentId }] }
              : { entries: entries() },
        }),
        commit: async (operationId, apply) => {
          if (conflict) return null
          const profile = {
            revision: current[agent].revision,
            entries: entries(),
          }
          const nextRevision = crypto.randomUUID()
          if (
            !apply({
              authority,
              healthRevision: approved.healthRevision,
              writable: true,
              approved,
              profile,
              nextRevision,
            })
          )
            return null
          current[agent] = {
            ...current[agent],
            name: profile.entries[upstreamAgentId].name,
            avatar: profile.entries[upstreamAgentId].identity?.avatar,
            revision: nextRevision,
          }
          return { revision: nextRevision, completedAt: Date.now() }
        },
      },
      pair.privateKey
    )
    if (method === 'arcforge.inventory.read') {
      const report = await connector.read(query)
      if (tamper === query.kind) report.body += ' '
      return report
    }
    assert.equal(
      method,
      approved.action === 'agent.picture'
        ? 'arcforge.inventory.picture'
        : 'arcforge.inventory.rename'
    )
    assert.deepEqual(Object.keys(query).sort(), [
      'enrollmentRevision',
      'operationId',
    ])
    assert.equal(query.operationId, approved.operationId)
    const result = await connector.execute(approved)
    if (tamper === 'receipt') result.signature = 'x'.repeat(86)
    return result
  }
  const lab = await createAgentLab({
    load,
    data,
    pg,
    system: pools.system,
    client,
  })
  const pip = { account: 'c235hc', id: 'bst234', host: 'bst234' }
  assert.equal((await lab.launch('bst234', [pip])).status, 303)
  assert.equal((await lab.launch('bst234', [{ ...pip, account: 'c7k2mq' }])).status, 404)
  assert.equal((await lab.launch('bnv789', rows)).status, 303)
  assert.equal((await lab.launch('bnv789', [])).status, 404)
  assert.equal((await lab.launch('bbc123', rows)).status, 503)
  const change = async (id, label, role = 'owner', image = false) => {
    const url = new URL(
      'http://localhost/api/claws/' + id + (image ? '/avatar' : '/label')
    )
    const res = await lab.rename(
      new Request(url, {
        method: 'PUT',
        body: JSON.stringify(image ? { avatar: label } : { label }),
      }),
      {
        url,
        identity: { uid: 'owner' },
        dir: {
          roleOf: async () => role,
          inGroup: async () => {
            await pg.query('SELECT 1')
            return false
          },
        },
        data,
      },
      rows
    )
    return [res.status, await res.json()]
  }
  assert.equal((await change('bbc123', 'Bad', 'member'))[0], 403)
  assert.equal((await change('bef456', 'Invisible'))[0], 404)
  for (const method of ['agents.list', 'profile.read']) {
    tamper = method
    assert.equal((await change('bbc123', 'Reject'))[0], 503)
    assert.equal(current.bbc123.name, 'Scout')
  }
  tamper = undefined
  assert.equal((await change('bbc123', 'x'.repeat(61)))[0], 400)
  assert.deepEqual(await change('bbc123', ' Orbit '), [
    200,
    { label: 'Orbit', pending: false },
  ])
  assert.deepEqual(await change('bnv789', 'Delta', 'admin'), [
    200,
    { label: 'Delta', pending: false },
  ])
  const state = await pg.query(
    'select w.box_id,w.fields,w.version,r.applied_version,r.results from console.box_wanted_state w join console.box_reported_state r using(box_id) order by 1'
  )
  assert.equal(state.rows.length, 2)
  assert.equal(JSON.parse(state.rows[0].fields)['agent.name'], 'Orbit')
  for (const r of state.rows) {
    assert.equal(r.version, r.applied_version)
    assert.equal(JSON.parse(r.results)['agent.name'], 'applied')
  }
  const scoped = await lab.list([
    { account, name: 'bnv789' },
    { account: 'another', name: 'bnv789' },
  ])
  assert.equal(scoped[0].label, 'Delta')
  assert.equal(scoped[0].url, current.bnv789.url)
  assert.equal(scoped[1].url, undefined)
  const offline = await createAgentLab({
    load,
    data,
    pg,
    system: pools.system,
    client: async () => {
      throw Error()
    },
  })
  assert.equal(
    (await offline.list([{ account, name: 'bbc123' }]))[0].connection,
    'stale'
  )
  const picture =
    'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
  assert.equal((await change('bnv789', picture, 'member', true))[0], 403)
  assert.equal(
    (await change('bnv789', 'https://example.org/img.png', 'owner', true))[0],
    400
  )
  assert.equal((await change('bnv789', picture, 'owner', true))[0], 200)
  assert.equal(current.bnv789.avatar, picture)
  assert.equal(current.bnv789.name, 'Delta')
  assert.equal(current.bbc123.avatar, undefined)
  tamper = 'receipt'
  assert.equal((await change('bnv789', 'Unconfirmed'))[0], 503)
  tamper = undefined
  const stages = await pg.query(
    'select stage from console.customize_operations order by stage'
  )
  assert.deepEqual(
    stages.rows.map((r) => r.stage),
    ['applied', 'applied', 'applied', 'dispatched']
  )
  assert.equal((await change('bnv789', 'Retry'))[0], 409)
  assert.equal((await change('bbc123', null))[1].label, 'Scout')
  conflict = true
  assert.equal((await change('bbc123', 'Fail'))[0], 503)
  assert.equal(
    (await lab.list([{ account, name: 'bbc123' }]))[0].label,
    'Scout'
  )
  conflict = false
  assert.equal((await change('bbc123', null))[0], 409)
})
