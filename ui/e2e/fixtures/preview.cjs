const fs = require('fs'),
  p = require('path'),
  http = require('http')
const base = p.resolve(__dirname, '../..')
const full = process.argv.includes('--full-lab')
const vmAgents = process.argv.includes('--vm-agents')
const sandbox = (full || process.argv.includes('--vm-agents')) && process.env.LOCAL_BILLING_SANDBOX === '1'
const agents = full || process.argv.includes('--agent-lab')
if (process.argv.includes('--vm-agents') && (!agents || full)) throw Error('VM agents require the separate Agents lab')
const root = full && process.env.FULL_STATIC || p.resolve(base, 'dist-local')
const real = full || process.argv.includes('--real-lab')
const billing = process.argv.includes('--billing-lab')
const lab = real || process.argv.includes('--support-lab')
const port = Number(process.env.PORT || (real ? 32886 : agents ? 32888 : billing ? 32887 : lab ? 32885 : 32883))
if (billing && (lab || port !== 32887 || process.argv.includes('--persist') || process.argv.includes('--check')))
  throw Error('Billing Lab requires its own disposable preview')
if (agents && !full && (billing || lab || port !== 32888)) throw Error('Use a separate Agents lab port')
if (lab && (port!==(real?32886:32885) || process.argv.includes('--persist') || process.argv.includes('--check'))) throw Error('Support and full labs require their own port without --persist or --check')
if (!Number.isInteger(port) || port < 1024 || port > 65535)
  throw Error('Invalid PORT')
if ((!lab || real) && !billing) fs.accessSync(p.join(root, 'index.html'))
async function start() {
  const {vmAccessWrite}=await import('./vm-access.mjs')
  const { openConsole } = await import('./console.mjs')
  const balances = billing ? await (await import('./billing-lab.mjs')).billingLab() : null
  // The full lab searches public tools live. Its templates stay on the frozen
  // catalogue so agent creation is repeatable. Other labs never contact ClawHub.
  const hub=(!full && (agents||billing||lab))||process.argv.includes('--bare')||process.argv.includes('--check')?null:require('./clawhub.cjs').clawHubPreview({templates:!full})
  const credits = sandbox ? (await import('./sandbox-credits.mjs')).sandboxCredits() : undefined
  const app = await openConsole(
    process.argv.includes('--persist')
      ? p.join(base, (vmAgents ? '.vm-pg-' : '.preview-pg-') + port)
      : undefined,hub,lab,real, billing ? () => balances.get('reflected') : undefined,agents,credits
  )
  const snapshot = p.join(__dirname, 'catalog.json')
  if (full || (!agents && !lab && !hub && !process.argv.includes('--bare'))) {
    const rows = JSON.parse(fs.readFileSync(snapshot, 'utf8'))
    await app.pg.transaction(async (tx) => {
      await tx.exec('delete from fixture.catalog')
      for (const row of rows) {
        if (
          !row.path.startsWith('/api/preview/clawhub-template') ||
          !['application/json', 'image/png'].includes(row.mime)
        )
          throw Error('Invalid catalog')
        await tx.query(
          'insert into fixture.catalog(path,mime,data) values ($1,$2,$3)',
          [row.path, row.mime, Buffer.from(row.data, 'base64')]
        )
      }
    })
  }
  const mime = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css',
    '.js': 'application/javascript',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.woff2': 'font/woff2',
    '.webp': 'image/webp',
    '.jpg': 'image/jpeg',
    '.json': 'application/json',
    '.webmanifest': 'application/manifest+json',
  }
  const server = http.createServer(async (req, res) => {
    try {
      const securityPost=vmAgents&&req.method==='POST'&&['/api/me/account/action','/api/me/account/unlink','/api/me/account/sign-out'].includes(req.url.split('?')[0])
      if (
        !['127.0.0.1:' + port, 'localhost:' + port].includes(
          req.headers.host
        ) ||
        !['GET', 'PUT'].includes(req.method) && !securityPost && !(vmAgents && vmAccessWrite(req.method,req.url)) &&
        !(sandbox && req.method==='POST' && req.url==='/api/accounts/c7k2mq/topups') && !(lab && req.method==='POST' && /^\/api\/staff\/tickets\/s[a-z0-9]{9}\/draft-note$/.test(req.url)) && !(req.method==='POST' && /^\/api\/accounts\/c[a-z0-9]{5}\/(?:billing\/(?:preview-card|portal)|customize|template-agents|tickets(?:\/s[a-z0-9]{9}\/messages)?)$/.test(req.url))
      )
        return res.writeHead(403).end('Method not allowed')
      const u = new URL(req.url, 'http://127.0.0.1:' + port),
        s = u.pathname
      // Both Checkout exits return here. Never infer payment from the URL.
      if (sandbox && req.method === 'GET' && s === '/' && /^[a-f0-9-]{36}$/.test(u.searchParams.get('topup')))
        return res.writeHead(303, {location: '/billing?account=c7k2mq&checkout=return', 'cache-control': 'no-store'}).end()
      if (billing && req.method !== 'GET') return res.writeHead(403).end()
      if(s.startsWith('/api/preview/open/') && (!agents || req.method!=='GET' ||
        req.headers['sec-fetch-site']!=='same-origin' || req.headers['sec-fetch-mode']!=='navigate' ||
        req.headers['sec-fetch-user']!=='?1' || req.headers['sec-fetch-dest']!=='document'))return res.writeHead(403).end()
      let init
      if (req.method !== 'GET') {
        if (
          req.method==='PUT' && !(vmAgents && vmAccessWrite(req.method,s)) && !(vmAgents && /^\/api\/(?:accounts\/c[a-z0-9]{5}\/(?:name|preferences)|me\/account\/name)$/.test(s)) && !(agents && /^\/api\/claws\/[bc][a-z0-9]{5}\/(?:label|avatar)$/.test(s)) && !/^\/api\/accounts\/c[a-z0-9]{5}\/primary-agent$/.test(s) && !/^\/api\/accounts\/c[a-z0-9]{5}\/tickets\/s[a-z0-9]{9}(?:\/read)?$/.test(
            s
          ) ||
          req.headers.origin !== 'http://' + req.headers.host ||
          req.headers['content-type'] !== 'application/json' && !(securityPost&&s==='/api/me/account/action'&&req.headers['content-type']==='application/x-www-form-urlencoded')
        )
          return res.writeHead(403).end()
        let body = ''
        for await (const chunk of req) {
          body += chunk
          if (body.length > (req.method==='POST'?(s.endsWith('/messages')||s.endsWith('/tickets')?2000000:524288):agents && s.endsWith('/avatar') ? 16500 : 2048)) return res.writeHead(413).end()
        }
        init = {
          method: req.method,
          headers: { 'content-type': 'application/json' },
          body,
        }
      }
      res.setHeader('cache-control', 'no-store')
      res.setHeader(
        'Content-Security-Policy',
        "connect-src 'self'; form-action 'self'; frame-src 'self' blob:; img-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'"
      )

      if(lab && s==='/api/preview/support-lab' && req.method==='GET')
        return res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({desk:real?'chatwoot-ce':'local-only',agent:'support-lab'}))
      if (vmAgents && s === '/review-mode') return res.writeHead(404).end()
      if (s === '/review-mode') {
        res.setHeader(
          'Set-Cookie',
          'mode=' +
            (['member', 'solo', 'staff', 'new', 'team', 'connected'].includes(
              u.search.slice(1)
            )
              ? u.search.slice(1)
              : 'team') +
            '; Path=/; SameSite=Strict'
        )
        return res.writeHead(302, { location: '/' }).end()
      }
      if(hub && await hub.handle(req,res,u))return
      const mode = req.headers.cookie?.match(/mode=(\w+)/)?.[1] || 'team'
      if (
        ['/api/', '/auth/', '/checkout/'].some((prefix) => s.startsWith(prefix))
      ) {
        const response = await app.read(u, mode, init)
        return res
          .writeHead(response.status, Object.fromEntries(response.headers))
          .end(Buffer.from(await response.arrayBuffer()))
      }
      if (billing || (lab && !real)) {
        // Reuse only public static files. Never proxy headers, API requests or writes.
        if(req.method!=='GET')return res.writeHead(403).end()
        const asset=p.extname(s)?s:'/index.html'
        if(!/^\/[a-zA-Z0-9_./-]+$/.test(asset)||asset.includes('..')||!Object.hasOwn(mime,p.extname(asset)))return res.writeHead(404).end()
        const upstream=await fetch((billing ? 'http://127.0.0.1:32886' : 'http://127.0.0.1:32883')+asset,{redirect:'error',signal:AbortSignal.timeout(5000)})
        if(!upstream.ok)return res.writeHead(404).end()
        return res.writeHead(200,{'content-type':mime[p.extname(asset)]}).end(Buffer.from(await upstream.arrayBuffer()))
      }
      const file = p.resolve(root, p.extname(s) ? '.' + s : 'index.html')
      if (!file.startsWith(p.resolve(root) + p.sep))
        return res.writeHead(404).end()
      let buf = fs.readFileSync(file)

      res
        .writeHead(200, {
          'content-type': mime[p.extname(file)] || 'application/octet-stream',
        })
        .end(buf)
    } catch {
      res.writeHead(404).end()
    }
  })
  await new Promise((resolve, reject) =>
    server.once('error', reject).listen(port, '127.0.0.1', resolve)
  )
  const url = 'http://127.0.0.1:' + port
  console.log('Ready', url)
  async function stop() {
    await new Promise((resolve) => server.close(resolve))
    await app.close()
  }
  if (process.argv.includes('--check')) {
    try {
      const assert = require('node:assert/strict')
      const check = (path, status, headers = {}, method = 'GET') =>
        new Promise((resolve, reject) => {
          http
            .request(url + path, { headers, method }, (res) => {
              const chunks = []
              res.on('data', (c) => chunks.push(c))
              res.on('end', () => {
                try {
                  assert.equal(res.statusCode, status, path)
                  resolve(Buffer.concat(chunks).toString())
                } catch (e) {
                  reject(e)
                }
              })
            })
            .on('error', reject)
            .end()
        })
      if (!process.argv.includes('--bare')) {
        const prefix = '/api/preview/clawhub-templates'
        const { templates } = JSON.parse(await check(prefix, 200))
        assert.ok(templates.length)
        for (const { id, version, icon } of templates) {
          JSON.parse(
            await check(
              prefix + '?' + new URLSearchParams({ id, version }),
              200
            )
          )
          if (icon) await check(icon, 200)
        }
        console.log('Templates checked', templates.length)
      }
      const html = await check('/', 200)
      const asset = html.match(/src="(\/assets\/[^"]+\.js)"/)[1]
      assert.ok((await check(asset, 200)).length > 1000)
      const funding = '/api/accounts/c7k2mq/billing/funding'
      const wallet = JSON.parse(
        await check(funding, 200, { host: 'localhost:' + port })
      )
      assert.equal(wallet.state, 'verified')
      await check(funding, 404, { cookie: 'mode=member' })
      await check('/', 403, { host: 'invalid.example' })
      await check('/', 403, {}, 'POST')
      console.log(
        'Checks passed. Catalog rows:',
        (await app.pg.query('select count(*) as n from fixture.catalog'))
          .rows[0].n
      )
    } finally {
      await stop()
    }
  } else {
    for (const signal of ['SIGINT', 'SIGTERM'])
      process.once(signal, () => stop().then(() => process.exit()))
  }
}
start().catch((e) => {
  console.error(e)
  process.exit(1)
})
