const { createServer } = require('node:http')
const { readFile } = require('node:fs/promises')
const { extname, resolve, sep } = require('node:path')
const { profileImagePreview } = require('./profile-image-preview.cjs')
const { profileLibraryPreview } = require('./profile-library-preview.cjs')
const { clawHubTemplatePreview } = require('./clawhub-template-preview.cjs')
const { nativeTemplatePreview } = require('./native-template-preview.cjs')
const { setupSyncPreview } = require('./setup-sync-preview.cjs')
const { profileGatewayPreview } = require('./profile-gateway-preview.cjs')
const { profileSpeechPreview } = require('./profile-speech-preview.cjs')

const port = Number(process.argv[3] ?? 31871)
const root = resolve(process.argv[2] || resolve(__dirname,'plan-draft-dist'))
const account = 'c7k2mq'
const origin = 'http://127.0.0.1:' + port
const handleProfileImages = profileImagePreview({ origin, accountId: account })
const profileLibrary = profileLibraryPreview({ origin, account, publicRoot: root })
const clawHub = clawHubTemplatePreview()
const setupSync = setupSyncPreview({ origin, account })
const handleTemplateOrder = require('./template-order-preview.cjs').templateOrderPreview({ origin, account, catalog: clawHub })
const handleNativeTemplate = nativeTemplatePreview({ origin, catalog: clawHub, setupSync })
const handleProfileBuild = profileGatewayPreview({ origin, publicRoot: root, readAvatar: profileLibrary.readAvatar })
const handleSpeech = profileSpeechPreview({ origin, apiKey: process.env.OPENAI_SPEECH_API_KEY })
const order = '0b0e7d3c-1111-4222-8333-444455556666'
const me = {
  email: 'owner@example.test',
  name: 'Preview owner',
  accounts: [{ id: account, name: 'Preview team', role: 'owner' }],
}
const product = {
  sku: 'personal',
  label: 'Personal',
  summary: 'Your own managed AI agent.',
  price_aud_month: 865,
  gst_percent: 10,
  gst_australia_only: true,
  ai_allowance: true,
  cancel_anytime: true,
  on_sale: true,
}
const types = {
  '.html': 'text/html', '.css': 'text/css', '.js': 'application/javascript',
  '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.webp': 'image/webp', '.wav': 'audio/wav',
}
let agentName = 'Barnacle'
const json = (res, data, status = 200) =>
  res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(JSON.stringify(data))

createServer(async (req, res) => {
  try {
    const url = new URL(req.url, origin)
    const orders = '/api/accounts/' + account + '/orders'
    if (await handleTemplateOrder(req, res, url)) return
    if (await clawHub.handle(req, res, url)) return
    if (await setupSync.handle(req, res, url)) return
    if (await handleNativeTemplate(req, res, url)) return
    if (await profileLibrary.handle(req, res, url)) return
    if (url.pathname === '/api/preview/profile-images') return await handleProfileImages(req, res, url)
    if (url.pathname === '/api/preview/profile-build') return await handleProfileBuild(req, res)
    if (url.pathname === '/api/preview/voice-sample') return await handleSpeech(req, res, url)
    if (url.pathname === '/api/me') return json(res, me)
    if (url.pathname === '/api/me/claws') return json(res, { claws: [] })
    if (url.pathname === orders && req.method === 'GET') return json(res, { products: [product] })
    if (url.pathname === orders && req.method === 'POST') {
      let body = ''
      for await (const chunk of req) body += chunk
      agentName = JSON.parse(body).agent_name || 'Barnacle'
      return json(res, { order_id: order }, 201)
    }
    if (url.pathname === orders + '/' + order + '/session') return json(res, { state: 'complete' })
    if (url.pathname === orders + '/' + order)
      return json(res, { status: 'confirmed', setup: 'in_progress', agent_name: agentName })
    if (url.pathname.startsWith('/api/')) return json(res, { error: 'Preview API route unavailable' }, 404)

    const file = resolve(root, extname(url.pathname) ? '.' + url.pathname : 'index.html')
    if (!file.startsWith(root + sep)) return res.writeHead(404).end()
    const content = await readFile(file)
    res.writeHead(200, { 'content-type': types[extname(file)] || 'application/octet-stream' }).end(content)
  } catch {
    res.writeHead(404).end()
  }
}).listen(port, '127.0.0.1', () => {
  process.stdout.write('Agent setup preview http://127.0.0.1:' + port + '/create-agent\n')
})
