// Cross-runtime proof with a disposable key, SQLite and synthetic supplier.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { DatabaseSync } from 'node:sqlite'
import { test } from 'node:test'
import { LocalPool } from './prepaid-allowance.mjs'
import { installFence } from './prepaid-fence.mjs'

test('gateway holds two slots, edge uses one, gateway settles one actual once', { timeout: 30000 }, async t => {
  const windows = process.platform === 'win32'
  const child = spawn(windows ? 'wsl.exe' : 'python3',
    [...(windows ? ['--exec', 'python3'] : []), '-I', '-B', 'allowance-proof.py'],
    { cwd: import.meta.dirname, stdio: ['pipe', 'pipe', 'inherit'] })
  t.after(() => { child.stdin.destroy(); if (child.exitCode === null) child.kill() })
  const exit = new Promise((resolve, reject) => {
    child.once('exit', resolve)
    child.once('error', reject)
  })
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
  const { envelope, public: raw } = JSON.parse((await lines.next()).value)
  const a = envelope.allowance
  const key = await crypto.subtle.importKey('raw', Buffer.from(raw, 'hex'), 'Ed25519', false, ['verify'])
  t.mock.timers.enable({ apis: ['Date'], now: a.at })
  const db = new DatabaseSync(':memory:')
  t.after(() => db.close())
  const storage = {
    sql: { exec: (q, ...args) => db.prepare(q).all(...args) },
    transactionSync(fn) {
      db.exec('BEGIN IMMEDIATE')
      try { fn(); db.exec('COMMIT') } catch (e) { db.exec('ROLLBACK'); throw e }
    },
  }
  installFence(storage)
  const local = new LocalPool(storage, () => a)
  const prepare = async () => ['sk', 'proj', 'synthetic'].join('-')
  await local.install(envelope, key, prepare)
  let calls = 0, event
  const op = { ...a, requestId: 'request1', input: 'hello', outputLimit: 16, catalog: 'openai/' + a.model }
  const dispatch = () => local.dispatch(op, async () => { calls++; return new Response() },
    (response, claim) => {
      const { expires, freezeId, ...saved } = claim
      event = { ...saved, input: 8, output: 4, cached: 3, generationId: 'generation1' }
      return response
    })
  const results = await Promise.all([dispatch(), dispatch()])
  assert.deepEqual(results.map(r => r.status).sort(), [200, 409])
  assert.equal(calls, 1)
  const end = local.close(a.allowanceId)
  await assert.rejects(local.install(envelope, key, prepare))
  const slot = local.slot(a.allowanceId, 1)
  slot.receipt = { status: 'observed', event, sha256: slot.sha256, providerRequest: 'req_1' }
  child.stdin.end(JSON.stringify({ end, slot }) + '\n')
  assert.equal((await lines.next()).value, 'matched')
  assert.equal(await exit, 0)
})
