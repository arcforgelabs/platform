import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { readFileSync, chmodSync, rmSync } from 'node:fs'
import { createServer } from 'node:http'
import { openBilling } from './private-billing.mjs'

async function main() {
  const keys = JSON.parse(
    readFileSync(process.env.CREDENTIALS_DIRECTORY + '/sandbox', 'utf8')
  )
  const billing = await openBilling({
    ...keys,
    toAudE8: (nanos, at = 0) =>
      Number(
        execFileSync(
          '/usr/bin/python3',
          ['-I', '/usr/local/lib/arc-billing/inference_fx.py', String(nanos), String(at)],
          { env: {}, timeout: 12000, encoding: 'utf8' }
        )
      ),
    origin: 'http://127.0.0.1:32886',
    dbPath: '/var/lib/arc-billing/credits.db',
  })
  if (process.argv[2] === '--two-account-check') {
    const { verifyTwoAccounts } = await import('./two-account-check.mjs')
    await verifyTwoAccounts(billing)
    billing.close()
    return
  }
  let secret
  const hooks = createServer(async (req, res) => {
    try {
      if (req.method !== 'POST' || req.url !== '/webhooks/stripe')
        return res.writeHead(404).end()
      const chunks = []
      let n = 0
      for await (const chunk of req) {
        n += chunk.length
        if (n > 262144) return res.writeHead(413).end()
        chunks.push(chunk)
      }
      const request = new Request('http://127.0.0.1/webhooks/stripe', {
        method: 'POST',
        body: Buffer.concat(chunks),
        headers: { 'stripe-signature': req.headers['stripe-signature'] || '' },
      })
      res.writeHead(await billing.webhook(request, secret)).end()
    } catch {
      res.writeHead(503).end()
    }
  })
  hooks.listen(0, '127.0.0.1')
  await once(hooks, 'listening')
  const cli = spawn(
    '/usr/local/lib/arc-billing/stripe',
    [
      'listen',
      '--skip-update',
      '--events',
      'checkout.session.completed,checkout.session.async_payment_succeeded,checkout.session.async_payment_failed',
      '--forward-to',
      'http://127.0.0.1:' + hooks.address().port + '/webhooks/stripe',
    ],
    {
      env: { STRIPE_API_KEY: keys.stripeKey, HOME: '/run/arc-billing' },
      stdio: ['ignore', 'pipe', 'pipe'],
    }
  )
  // Never log the CLI banner, signing secret, event IDs or payloads.
  cli.on('exit', () => process.exit(1))
  cli.on('error', () => process.exit(1))
  await new Promise((resolve, reject) => {
    const timer = setTimeout(
      () => reject(new Error('Listener unavailable')),
      20000
    )
    for (const stream of [cli.stdout, cli.stderr]) {
      let buffer = ''
      stream.on('data', (data) => {
        if (secret) return
        buffer = (buffer + data).slice(-4096)
        const match = buffer.match(/whsec_[a-zA-Z0-9]+(?=\s|\x1b)/)
        if (match) {
          secret = match[0]
          buffer = ''
          clearTimeout(timer)
          resolve()
        }
      })
    }
  })
  const socket = '/run/arc-billing/billing.sock'
  rmSync(socket, { force: true })
  let busy = false
  const server = createServer(async (req, res) => {
    function reply(code, value) {
      res.writeHead(code, {
        'Content-Type': 'application/json',
        'Cache-Control': 'no-store',
      })
      res.end(JSON.stringify(value))
    }
    try {
      if (req.method === 'GET') {
        if (req.url === '/packs')
          return reply(200, { packs: await billing.packs() })
        if (req.url === '/statement')
          return reply(200, await billing.statement())
        const page = /^\/(studio\/)?receipts\?start=([0-9-]{10})&end=([0-9-]{10})&before=([a-zA-Z0-9_-]{0,100})$/.exec(req.url)
        if (page) {
          const [, studio, start, end, before] = page
          if (studio) billing.second()
          return reply(200, billing.receiptPage(!!studio,start,end,before || '~'))
        }
        if (req.url === '/receipts') return reply(200, billing.receipts())
        if (req.url === '/bindings')
          return reply(200, { studio: billing.hasStudio(), receiptPages: true })
        if (req.url === '/studio/receipts')
          return reply(200, billing.second().receipts())
        if (req.url === '/studio/balance')
          return reply(200, {
            balanceE8: (await billing.studioBalance()).balanceE8,
            ...billing.second().outstanding(),
          })
        if (req.url === '/balance')
          return reply(200, {
            ...(await billing.balance()),
            ...billing.north.outstanding(),
          })
        if (req.url === '/status')
          return reply(200, {
            ...(await billing.status()),
            signed: billing.signed(),
          })
      }
      if (req.method === 'POST' && req.url === '/usage') {
        if (busy) return reply(409, {})
        busy = true
        try {
          return reply(200, await billing.usage())
        } finally {
          busy = false
        }
      }
      if (
        req.method !== 'POST' ||
        !['/topups', '/inference', '/reserve', '/queue', '/release', '/studio/reserve', '/studio/queue', '/studio/release'].includes(
          req.url
        )
      )
        return reply(404, {})
      let raw = ''
      for await (const chunk of req) {
        raw += chunk
        if (raw.length > 1024) return reply(413, {})
      }
      if (req.url === '/studio/release')
        return reply(200, billing.second().release(JSON.parse(raw)))
      if (req.url === '/studio/reserve')
        return reply(200, await billing.second().reserve(JSON.parse(raw)))
      if (req.url === '/studio/queue')
        return reply(200, await billing.queue(JSON.parse(raw), billing.second()))
      if (req.url === '/release')
        return reply(200, billing.release(JSON.parse(raw)))
      if (req.url === '/reserve')
        return reply(200, await billing.reserve(JSON.parse(raw)))
      if (req.url === '/queue')
        return reply(200, await billing.queue(JSON.parse(raw)))
      if (req.url === '/inference')
        return reply(200, await billing.inference(JSON.parse(raw)))
      if (busy) return reply(409, {})
      busy = true
      try {
        return reply(201, await billing.create(JSON.parse(raw)))
      } finally {
        busy = false
      }
    } catch {
      reply(503, { error: 'Sandbox unavailable' })
    }
  })
  server.listen(socket, () => chmodSync(socket, 0o660))
  let checking = false
  setInterval(async () => {
    if (checking) return
    checking = true
    try {
      await billing.recover()
    } catch {
      console.error('Reconciliation pending')
    } finally {
      checking = false
    }
  }, 10000)
  // Recover events missed while the service was stopped.
  try {
    await billing.poll()
  } catch {
    console.error('Sandbox recovery failed')
  }
  setInterval(
    () => billing.poll().catch(() => console.error('Sandbox recovery failed')),
    300000
  )
}
main().catch(() => {
  console.error('Sandbox startup failed')
  process.exit(1)
})
