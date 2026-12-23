// Run with Node 24+ and Python 3.11+ with cryptography installed (WSL on Windows).
// Exercises the Worker modules with Node WebCrypto and SQLite, no HTTP listener.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { DatabaseSync } from 'node:sqlite'
import { test } from 'node:test'
import { installFence } from './prepaid-fence.mjs'
import { dedicatedSender } from './prepaid-send.mjs'

test('wallet signs once, Worker consumes once across simultaneous delivery and sender recreation', async t => {
  const windows = process.platform === 'win32'
  const data = execFileSync(windows ? 'wsl.exe' : 'python3',
    [...(windows ? ['--exec', 'python3'] : []), '-I', '-B', 'prepaid-proof.py'],
    { cwd: import.meta.dirname, timeout: 30000, encoding: 'utf8' })
  const { ticket, public: raw, epoch } = JSON.parse(data)
  ticket.signature = Buffer.from(ticket.signature, 'hex')
  const walletPublicKey = await crypto.subtle.importKey(
    'raw', Buffer.from(raw, 'hex'), 'Ed25519', false, ['verify'])
  t.mock.timers.enable({ apis: ['Date'], now: 86400001 })
  const db = new DatabaseSync(':memory:')
  t.after(() => db.close())
  const storage = {
    sql: { exec: (query, ...args) => db.prepare(query).run(...args) },
    transactionSync(fn) {
      db.exec('BEGIN IMMEDIATE')
      try { fn(); db.exec('COMMIT') } catch (e) { db.exec('ROLLBACK'); throw e }
    },
  }
  const calls = []
  function worker() {
    installFence(storage)
    return dedicatedSender({
      account: 'c00001', storage, walletPublicKey,
      current: () => ({
        account: 'c00001', customer: 'customer', contract: 'contract', grantId: 'grant',
        purchase: 'purchase', project: 'proj_fixture', serviceAccountId: 'svc', keyRef: 'key1',
        version: 1, revision: 1, policy: 'box_one', resource: 'box1', freezeId: epoch,
        mode: 'dedicated', active: true, frozen: false, fallback: false,
        priceId: 'price', model: 'model.1', credential: ['sk', 'proj', 'synthetic'].join('-'),
      }),
      transport(url, init) {
        calls.push({ url, body: JSON.parse(new TextDecoder().decode(init.body)) })
        return new Response('synthetic')
      },
    })
  }
  const send = worker()
  await assert.rejects(send({ ...ticket, input: 'changed' }), /held/)
  await assert.rejects(send({ ...ticket, maximumE8: 1 }), /held/)
  assert.equal(calls.length, 0)
  const results = await Promise.allSettled([send(ticket), send(ticket)])
  assert.equal(results.filter(r => r.status === 'fulfilled').length, 1)
  await assert.rejects(worker()(ticket), /held/)
  assert.deepEqual(calls, [{
    url: 'https://api.openai.com/v1/responses',
    body: { model: 'model.1', input: 'Offline test 🌏\n"quoted"', max_output_tokens: 32, store: false },
  }])
})
