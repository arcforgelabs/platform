const { randomUUID, createHash } = require('node:crypto')
const { mkdtemp, rm } = require('node:fs/promises')
const { tmpdir } = require('node:os')
const { join } = require('node:path')
const { DatabaseSync } = require('node:sqlite')
const { createGateway, reviewSnapshot } = require('./native-template-preview.cjs')

function templateOrderPreview({ origin, account, catalog }) {
  const db = new DatabaseSync(process.env.ARCFORGE_PROFILE_LIBRARY_DB ?? join(__dirname, 'profile-library-preview.sqlite'))
  db.exec(`CREATE TABLE IF NOT EXISTS preview_template_orders (
    id TEXT PRIMARY KEY, account TEXT NOT NULL, payload TEXT NOT NULL, archive BLOB
  )`)
  const reviews = new Map()
  let reviewing = false
  return async function handle(req, res, url) {
    const upload = url.pathname === '/api/preview/template-upload'
    if (!upload && url.pathname !== '/api/preview/template-orders') return false
    function send(status, data) {
      res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(JSON.stringify(data))
      return true
    }
    if (!upload && req.method === 'GET' && req.headers.host === new URL(origin).host) {
      const activityId = url.searchParams.get('activity')
      if (activityId) {
        const read = db.prepare(`SELECT json_extract(o.payload, '$.build') AS build,
          w.version AS revision FROM preview_template_orders o LEFT JOIN preview_setup_wanted w
          ON w.account = o.account AND w.draft = o.id WHERE o.account = ? AND o.id = ?`)
        res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-store' })
        let previous
        const timer = setInterval(publish, 2000)
        res.on('close', () => clearInterval(timer))
        function publish() {
          try {
            const row = read.get(account, activityId)
            if (!row?.build) return res.end('event: missing\ndata: {}\n\n')
            const build = JSON.parse(row.build)
            const entries = ['Order saved']
            if (row.revision) entries.push('Setup saved' + (row.revision > 1 ? ' · revision ' + row.revision : ''))
            entries.push(...(build.substeps ?? []), build.status)
            const data = JSON.stringify({ entries, build })
            if (data !== previous) res.write('data: ' + data + '\n\n')
            else res.write(': keepalive\n\n')
            previous = data
          } catch { res.end() }
        }
        publish()
        return true
      }
      const rows = db.prepare(`SELECT payload FROM preview_template_orders WHERE account = ?
        AND json_extract(payload, '$.build.startedAt') IS NOT NULL ORDER BY rowid DESC`).all(account)
      return send(200, { builds: rows.map(({ payload }) => JSON.parse(payload).build) })
    }
    if (req.method !== 'POST' || req.headers.origin !== origin || req.headers.host !== new URL(origin).host)
      return send(403, { error: 'Open the local preview to continue.' })
    if (upload && reviewing) return send(409, { error: 'Another archive is being reviewed. Try again shortly.' })
    const limit = upload ? 1048576 : 32768
    const chunks = []
    let size = 0
    for await (const chunk of req.iterator({ destroyOnReturn: false })) {
      size += chunk.length
      if (size > limit) { req.resume(); return send(413, { error: 'The selected file or order is too large.' }) }
      chunks.push(chunk)
    }
    const bytes = Buffer.concat(chunks)
    if (upload) {
      if (!bytes.length || bytes[0] !== 31 || bytes[1] !== 139) return send(400, { error: 'Choose an OpenClaw .tgz template.' })
      if (reviewing) return send(409, { error: 'Another review is in progress.' })
      reviewing = true
      let gateway, dir
      try {
        dir = await mkdtemp(join(tmpdir(), 'arc-forge-import-'))
        gateway = await createGateway(dir)
        const plan = await gateway.reviewUpload(bytes)
        const reviewId = randomUUID()
        const review = reviewSnapshot(reviewId, plan)
        if (!plan.planIntegrity) throw Error('Incomplete plan')
        const template = { kind: 'upload', name: plan.target?.name || plan.target?.agentId || 'Imported template',
          ref: 'sha256:' + createHash('sha256').update(bytes).digest('hex'), version: plan.target?.targetVersion || plan.manifestDisclosure?.source?.version || '',
          includes: review.plugins.map(item => item.pluginId), planIntegrity: plan.planIntegrity }
        const timer = setTimeout(() => reviews.delete(reviewId), 15 * 60_000)
        timer.unref()
        reviews.set(reviewId, { template, review, bytes, timer })
        return send(200, { review, template })
      } catch { return send(422, { error: 'OpenClaw could not review this archive. Check that it was built with openclaw templates build and retry.' }) }
      finally {
        try {
          await gateway?.stop()
          if (dir) await rm(dir, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 })
        } catch { console.warn('Could not clean up the isolated template review directory.') }
        finally { reviewing = false }
      }
    }
    try {
      const { name, template: chosen, plugins = [], pluginPolicy = {}, consent, gatewayId=null } = JSON.parse(bytes)
      if (gatewayId!==null && !['barnacle-gw','zephyr-gw','scout-gw','luna-gw'].includes(gatewayId))
        return send(400,{error:'Choose an available gateway.'})
      if (!name?.trim() || name.length > 64 || !Array.isArray(plugins) || plugins.length > 12) throw Error()
      const uploaded = chosen?.kind === 'upload' ? reviews.get(chosen.reviewId) : undefined
      if (chosen?.kind === 'upload' && (!uploaded || uploaded.review.blockers.length || (uploaded.review.needsConsent && consent !== true)))
        return send(409, { error: 'Review this archive and approve its requested access again.' })
      if (chosen && !uploaded && (chosen.kind !== 'registry' || !/^@openclaw\/[a-z0-9-]+$/.test(chosen.ref) || !chosen.version)) throw Error()
      const template = uploaded?.template ?? chosen
      const baseline = require('./planned-box-plugins.cjs')
      const disabled = pluginPolicy.deny ?? []
      let requiredPlugins = uploaded?.review.plugins.map(p => ({ ref: p.ref || p.pluginId, id: p.pluginId })) ?? []
      if (chosen?.kind === 'registry') {
        const entry = (await catalog.list()).find(item => item.id === chosen.ref && item.version === chosen.version)
        if (!entry) return send(409, { error: 'Refresh the template and review its current release.' })
        requiredPlugins = (await catalog.detail(entry)).dependencies.filter(d => d.kind === 'plugin')
      }
      const requiredIds = [...baseline.filter(p => p.required).map(p => p.id), ...requiredPlugins.flatMap(p =>
        [p.ref, p.id, baseline.find(item => item.ref === p.ref)?.id].filter(Boolean))]
      if (pluginPolicy.enabled === false || !Array.isArray(disabled) || requiredIds.some(id => disabled.includes(id)))
        return send(400, { error: 'Keep required plugins enabled, including the Arc Forge Connector and template dependencies.' })
      if (pluginPolicy.allow?.length) pluginPolicy.allow = [...new Set([...pluginPolicy.allow, ...requiredIds])]
      const plannedBoxPlugins = baseline.filter(p => !disabled.includes(p.id)).map(p => p.id)
      const id = randomUUID()
      const order = { id, name: name.trim(), template, plugins, pluginPolicy, plannedBoxPlugins, bundledTools: 'Arc Forge tools',
        hosting: { provider: 'Vultr', vcpu: 2, memoryGb: 8, gatewayId, mode:gatewayId?'existing':'new', additionalDailyCents:gatewayId?0:1091 }, ...(uploaded && { consent: consent === true }) }
      order.build = { id, name: order.name, startedAt: Date.now(), template: template?.name || 'Default agent',
        hosting: gatewayId ? gatewayId+' · A$0.00/day extra' : 'New gateway · Vultr · A$10.91/day', icon: null, completed: 1,
        steps: ['Save order and setup', ...(gatewayId?[]:['Prepare hosting']), 'Connect gateway', 'Apply agent setup'],
        status: gatewayId?'Waiting for gateway':'Waiting for hosting', preview: true }
      if (template?.kind === 'registry') {
        order.build.icon = (await catalog.list()).find(item => item.id === template.ref)?.icon ?? null
      }
      db.exec('BEGIN IMMEDIATE')
      try {
        db.prepare('INSERT INTO preview_template_orders VALUES (?, ?, ?, ?)').run(id, account, JSON.stringify(order), uploaded?.bytes ?? null)
        db.prepare('INSERT INTO preview_setup_wanted VALUES (?, ?, 1, ?)').run(account, id, JSON.stringify({
          template, fields: { 'agent.name': order.name }, setup: {
            plugins, pluginPolicy, plannedBoxPlugins, bundledTools: order.bundledTools, hosting: order.hosting,
            ...(uploaded && { archiveOrderId: id, review: uploaded.review, consent: order.consent }),
          },
        }))
        db.exec('COMMIT')
      } catch (error) { db.exec('ROLLBACK'); throw error }
      if (uploaded) { clearTimeout(uploaded.timer); reviews.delete(chosen.reviewId) }
      return send(201, { order })
    } catch { return send(400, { error: 'Could not save this preview order.' }) }
  }
}
module.exports = { templateOrderPreview }
