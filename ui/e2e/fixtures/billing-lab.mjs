// Developer-only integration. No production bindings or provider credentials.
import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import { openConsole } from './console.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const fence = readFileSync(
  resolve(root, 'scripts/clawrouter/prepaid-fence.mjs'),
  'utf8'
)
const body = 'synthetic operation'
const digest = createHash('sha256').update(body).digest('hex')

// The trusted claim is installed as fixture configuration, never read from the HTTP body.
const worker = `
import { installFence, sendOnce } from './fence.mjs'
export class Tenant {
  constructor(state, env) {
    this.store = state.storage
    this.expected = JSON.parse(env.EXPECTED)
    installFence(this.store)
  }
  async fetch(request) {
    const { claim, body, now, loseResponse } = await request.json()
    const authority = { currentAndVerified: (c, hash) =>
      hash === this.expected.digest &&
      this.expected.claims.some(expected =>
        Object.entries(expected).every(([k,v]) => c[k] === v)) }
    try {
      return await sendOnce(this.store, authority, claim, new TextEncoder().encode(body),
        () => {
          if (loseResponse) return new Response('response lost', { status: 504 })
          return new Response('ok')
        },
        () => now)
    } catch {
      return new Response('held', { status: 409 })
    }
  }
}
export default { fetch(request, env) {
  return env.TENANT.get(env.TENANT.idFromName('c7k2mq')).fetch(request)
} }
`

async function race(claim) {
  const retry = { ...claim, requestId: 'another' }
  const rebook = { ...claim, reservationId: 'another' }
  const uncertain = { ...claim, requestId: 'lost', reservationId: 'lost' }
  const mf = new Miniflare(
    convertV4MiniflareOptions({
      host: '127.0.0.1',
      port: 0,
      cf: false,
      compatibilityDate: '2025-01-01',
      modules: [
        { type: 'ESModule', path: 'lab.mjs', contents: worker },
        { type: 'ESModule', path: 'fence.mjs', contents: fence },
      ],
      bindings: {
        EXPECTED: JSON.stringify({
          claims: [claim, retry, rebook, uncertain],
          digest,
        }),
      },
      durableObjects: { TENANT: { className: 'Tenant', useSQLite: true } },
      outboundService: () => {
        throw Error('No network in Billing Lab')
      },
    })
  )
  try {
    const send = async (changes = {}) => {
      const request = JSON.stringify({ claim, body, now: claim.at, ...changes })
      const response = await mf.dispatchFetch('http://localhost/', {
        method: 'POST',
        body: request,
      })
      await response.text()
      return response.status
    }
    assert.equal(await send({ body: 'different' }), 409)
    assert.equal(await send({ claim: { ...claim, revision: 2 } }), 409)
    assert.equal(
      await send({ claim: { ...claim, freezeId: '0'.repeat(64) } }),
      409
    )
    assert.equal(await send({ now: claim.expires }), 409)
    assert.deepEqual((await Promise.all([send(), send()])).sort(), [200, 409])
    assert.equal(await send(), 409)
    assert.equal(await send({ claim: retry }), 409)
    assert.equal(await send({ claim: rebook }), 409)
    assert.equal(await send({ claim: uncertain, loseResponse: true }), 504)
    assert.equal(await send({ claim: uncertain }), 409)
  } finally {
    await mf.dispose()
  }
}

export async function billingLab() {
  const snapshots = new Map()
  let snapshot
  const app = await openConsole(
    undefined,
    undefined,
    false,
    false,
    () => snapshot
  )
  const windows = process.platform === 'win32'
  const child = spawn(
    windows ? 'wsl.exe' : 'python3',
    [...(windows ? ['--exec', 'python3'] : []), '-B', 'local_lab.py'],
    {
      cwd: resolve(root, 'scripts/billing'),
      stdio: ['pipe', 'pipe', 'inherit'],
      timeout: 60000,
    }
  )
  const closed = once(child, 'close')
  const funding = (id, role) =>
    app.read(
      new URL('/api/accounts/' + id + '/billing/funding', 'http://localhost'),
      role
    )
  try {
    const stages = []
    for await (const line of createInterface({ input: child.stdout })) {
      const data = JSON.parse(line)
      if (data.claim) {
        await race(data.claim)
        child.stdin.end('one synthetic send\n')
        continue
      }
      snapshot = data
      snapshots.set(data.stage, data)
      assert.equal(data.account, 'c7k2mq')
      const response = await funding(data.account)
      assert.equal(response.status, 200)
      const wallet = await response.json()
      assert.equal(wallet.availableE8, data.availableE8)
      stages.push(data.stage)
      console.log(
        'Synthetic',
        data.stage,
        'available AUD',
        (wallet.availableE8 / 1e8).toFixed(2)
      )
    }
    assert.equal((await closed)[0], 0)
    assert.deepEqual(stages, [
      'start',
      'reserved',
      'usage',
      'accepted',
      'reflected',
    ])
    assert.equal((await funding('c7k2mq', 'member')).status, 404)
    assert.equal((await funding('c235hc')).status, 404)
    console.log(
      'PASS. One synthetic dispatch, one daily event, one reflected deduction.'
    )
    return snapshots
  } finally {
    child.stdin.destroy()
    if (child.exitCode === null) child.kill()
    await app.close()
  }
}

if (import.meta.main) await billingLab()
