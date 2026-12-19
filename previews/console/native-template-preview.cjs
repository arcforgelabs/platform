const { execFile, spawn } = require('node:child_process')
const { randomBytes, randomUUID } = require('node:crypto')
const { once } = require('node:events')
const { mkdir, open, readFile, writeFile } = require('node:fs/promises')
const { createServer } = require('node:net')
const { homedir } = require('node:os')
const { join } = require('node:path')
const { pathToFileURL } = require('node:url')
const { promisify } = require('node:util')
const { setTimeout: delay } = require('node:timers/promises')
const { draftId } = require('./setup-sync-preview.cjs')

const exec = promisify(execFile)
const loopback = '127.0.0.1'
const reviewLifetime = 15 * 60_000
const cli = process.env.ARCFORGE_PREVIEW_OPENCLAW ?? join(process.env.APPDATA ?? homedir(), 'npm/node_modules/openclaw/openclaw.mjs')
const connector = process.env.ARCFORGE_PREVIEW_CONNECTOR ?? join(homedir(), '.codex/worktrees/gateway-profile-voice/platform/extensions/connector/lib/sync.js')

async function freePort() {
  const server = createServer().listen(0, loopback)
  await once(server, 'listening')
  const { port } = server.address()
  const closed = once(server, 'close')
  server.close()
  await closed
  return port
}

async function createGateway(directory) {
  await mkdir(directory, { recursive: true })
  const config = join(directory, 'openclaw.json')
  await writeFile(config, JSON.stringify({ gateway: { mode: 'local', bind: 'loopback', auth: { mode: 'token' } } }), { flag: 'wx' }).catch((error) => {
    if (error.code !== 'EEXIST') throw error
  })
  const port = String(await freePort())
  const url = `ws://${loopback}:${port}`
  const env = Object.fromEntries(['PATH', 'SystemRoot', 'TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA'].flatMap((name) =>
    process.env[name] ? [[name, process.env[name]]] : []))
  Object.assign(env, {
    OPENCLAW_HOME: directory, OPENCLAW_STATE_DIR: directory, OPENCLAW_CONFIG_PATH: config,
    OPENCLAW_GATEWAY_TOKEN: randomBytes(32).toString('hex'), OPENCLAW_SKIP_CHANNELS: '1', OPENCLAW_DISABLE_BONJOUR: '1',
  })
  const processOptions = { env, windowsHide: true }
  const log = await open(join(directory, 'gateway.log'), 'a')
  const child = spawn(process.execPath, [cli, 'gateway', 'run', '--port', port, '--bind', 'loopback'], {
    ...processOptions, stdio: ['ignore', log.fd, log.fd],
  })
  let exited = false
  const stopped = new Promise((resolve) => {
    function finish() { exited = true; resolve() }
    child.once('exit', finish)
    child.once('error', finish)
  })
  await log.close()
  const stop = async () => {
    if (!exited) child.kill()
    await stopped
  }
  const run = (...args) => exec(process.execPath, [cli, ...args], { ...processOptions, timeout: 130_000, maxBuffer: 8 * 1024 * 1024 })
  async function call(method, params) {
    const response = await run('gateway', 'call', method, '--port', port, '--expect-url', url, '--timeout', '120000', '--json', '--params', JSON.stringify(params))
    return JSON.parse(response.stdout)
  }
  try {
    // Wait for this specific loopback gateway before making an operator call.
    const deadline = Date.now() + 25_000
    while (!exited && Date.now() < deadline) {
      try {
        const response = await fetch(`http://${loopback}:${port}/healthz`, { signal: AbortSignal.timeout(600) })
        if (response.ok) return { call, stop, run, config, reviewUpload(bytes) {
          const sdk = join(cli, '..', 'dist/plugin-sdk/gateway-runtime.js')
          return new Promise((resolve, reject) => {
            const child = execFile(process.execPath, [join(__dirname, 'template-upload-plan.cjs'), sdk, port], {
              ...processOptions, timeout: 135_000, maxBuffer: 16 * 1024 * 1024,
            }, (error, output) => {
              if (error) return reject(Error('OpenClaw could not review this archive.'))
              try { resolve(JSON.parse(output)) } catch (error) { reject(error) }
            })
            child.stdin.on('error', () => {})
            child.stdin.end(JSON.stringify({ source: { kind: 'upload', archiveBase64: bytes.toString('base64') } }))
          })
        } }
      } catch { /* The child is still starting. */ }
      await delay(300)
    }
    throw Error('Could not start the isolated Gateway')
  } catch (error) {
    await stop()
    throw error
  }
}

function reviewSnapshot(reviewId, plan, contents) {
  const files = new Map()
  for (const action of plan.actions ?? []) {
    if (action.effect?.type === 'workspace-file') {
      files.set(action.effect.destination, { path: action.effect.destination })
    }
  }
  for (const file of plan.reviewFiles ?? []) {
    for (const path of file.workspacePaths?.length ? file.workspacePaths : [file.path]) files.set(path, { path, content: file.content })
  }
  for (const instruction of contents?.instructions ?? []) {
    const file = files.get(instruction.name) ?? files.get(`workspace/${instruction.name}`)
    if (file && !file.content && instruction.excerpt) file.content = instruction.excerpt
  }
  return {
    reviewId,
    target: plan.target,
    files: [...files.values()],
    plugins: plan.pluginReviews.map(({ pluginId, ownerAction, source, ref, version, path, declaredCapabilities, capabilityGrants, capabilityGrantsByPluginId, riskWarning }) =>
      ({ pluginId, ownerAction, source, ref, version, path, declaredCapabilities, capabilityGrants, capabilityGrantsByPluginId, riskWarning })),
    skillWarnings: plan.skillReviews.map(({ ref, path, riskWarning }) => ({ ref, path, riskWarning })),
    trustWarning: plan.trustWarning,
    blockers: (plan.blockers ?? []).map(({ message }) => message),
    // Native plan actions include clean skills, workspace writes, MCP servers and scheduled work.
    actions: plan.actions,
    capabilities: plan.capabilities,
    configuredAccess: plan.configuredAccess,
    scheduledJobs: plan.scheduledJobs,
    skills: contents?.skills,
    integrations: contents?.integrations,
    integrity: plan.manifestDisclosure?.source?.integrity,
    needsConsent: Boolean(plan.riskAcknowledgementRequired || plan.trustWarning || plan.skillReviews.length ||
      plan.pluginReviews.some((plugin) => plugin.ownerAction === 'install')),
  }
}

function nativeTemplatePreview({ origin, catalog, setupSync }) {
  const states = new Map()
  const port = new URL(origin).port
  const base = join(__dirname, 'profile-gateway-builds', 'clawhub', port)

  function send(res, status, data) {
    return res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(JSON.stringify(data))
  }

  async function dispose(draft, pending) {
    clearTimeout(pending.timer)
    try { await pending.gateway?.stop() } finally {
      if (states.get(draft) === pending) states.delete(draft)
    }
  }

  return async function handle(req, res, url) {
    const review = url.pathname === '/api/preview/clawhub-template-review'
    const add = url.pathname === '/api/preview/clawhub-template-add'
    if (!review && !add) return false
    if (req.method !== 'POST') { send(res, 405, { error: 'Use the setup page.' }); return true }
    if (req.headers.origin !== origin || req.headers.host !== new URL(origin).host) {
      send(res, 403, { error: 'Open the local preview to continue.' }); return true
    }
    if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
      send(res, 415, { error: 'Expected JSON.' }); return true
    }
    let input
    try {
      let body = ''
      for await (const chunk of req.iterator({ destroyOnReturn: false })) {
        body += chunk
        if (body.length > 4096) { req.resume(); send(res, 413, { error: 'Request is too large.' }); return true }
      }
      input = JSON.parse(body)
    } catch { send(res, 400, { error: 'Could not read this request.' }); return true }
    const { draft, revision, reviewId, consent, cancel } = input ?? {}
    if (typeof draft !== 'string' || !draftId.test(draft)) { send(res, 400, { error: 'Invalid setup draft.' }); return true }
    const pending = states.get(draft)
    if (pending?.busy) { send(res, 409, { error: 'OpenClaw is still working on this draft.' }); return true }
    if (review && cancel === true) {
      if (pending?.id === reviewId && pending) await dispose(draft, pending)
      send(res, 200, { cancelled: true }); return true
    }
    const setup = setupSync.read(draft)
    if (!setup || setup.wanted.version !== revision) { send(res, 409, { error: 'Setup choices changed. Open a fresh review.' }); return true }
    const source = setup.template
    const directory = join(base, draft)
    const receiptPath = join(directory, 'add-receipt.json')
    const receipt = await readFile(receiptPath, 'utf8').then(JSON.parse, () => null)
    if ((receipt?.status === 'complete' || receipt?.status === 'partial') &&
        receipt.source.ref === source.ref && receipt.source.version === source.version) {
      send(res, 200, { result: receipt }); return true
    }
    if (receipt) { send(res, 409, { error: 'This draft already attempted Add. Check the Gateway before trying again.', agentId: receipt.id }); return true }

    if (review) {
      const candidates = await catalog.list().catch(() => null)
      if (!candidates) { send(res, 502, { error: 'ClawHub is unavailable. Try again.' }); return true }
      if (!candidates.some((template) => template.id === source.ref)) {
        send(res, 400, { error: 'Choose an available ClawHub template.' }); return true
      }
      const current = states.get(draft)
      if (current?.busy) { send(res, 409, { error: 'OpenClaw is still working on this draft.' }); return true }
      if (!current && states.size >= 2) { send(res, 429, { error: 'Too many open reviews. Try again shortly.' }); return true }
      const next = current ?? {}
      next.busy = true
      clearTimeout(next.timer)
      states.set(draft, next)
      try {
        next.gateway ??= await createGateway(directory)
        next.source = { packageName: source.ref, version: source.version }
        next.revision = revision
        next.plan = await next.gateway.call('templates.add.plan', { source: next.source, agentId: `agent-${draft.slice(0, 8)}` })
        if (next.plan.operation !== 'add' || !next.plan.planIntegrity || !Array.isArray(next.plan.actions) ||
            !Array.isArray(next.plan.pluginReviews) || !Array.isArray(next.plan.skillReviews)) throw Error('Invalid native Add review')
        next.id = randomUUID()
        const detail = await next.gateway.call('templates.catalog.detail', next.source).catch(() => null)
        next.snapshot = reviewSnapshot(next.id, next.plan, detail?.detail?.contents)
        next.timer = setTimeout(() => void dispose(draft, next), reviewLifetime)
        next.timer.unref()
        send(res, 200, { review: next.snapshot })
      } catch (error) {
        await writeFile(join(directory, 'review-error.log'), error.stderr || error.message).catch(() => {})
        await dispose(draft, next)
        send(res, 502, { error: 'OpenClaw could not review this release. Try again.' })
      } finally { next.busy = false }
    } else {
      if (!pending || pending.id !== reviewId || pending.revision !== revision ||
          pending.source.packageName !== source.ref || pending.source.version !== source.version) {
        send(res, 409, { error: 'Open a fresh review for this release.' }); return true
      }
      if (pending.snapshot.blockers.length || (pending.snapshot.needsConsent && consent !== true)) {
        send(res, 400, { error: 'Review the requested access and check the profile before adding.' }); return true
      }

      pending.busy = true
      clearTimeout(pending.timer)
      const { plan, gateway } = pending
      const receipt = { source, status: 'started', id: plan.target.agentId }
      try {
        // Keep a receipt before apply. A timeout must never admit a second agent silently.
        await writeFile(receiptPath, JSON.stringify(receipt), { flag: 'wx' })
        const result = await gateway.call('templates.add.apply', {
          source: pending.source,
          agentId: plan.target.agentId,
          planIntegrity: plan.planIntegrity,
          ...(consent && { acknowledgeClawHubRisk: true }),
          acknowledgeCapabilities: plan.pluginReviews.filter(({ ownerAction }) => ownerAction === 'install').map((plugin) => ({
            actionId: plugin.actionId, pluginId: plugin.pluginId, reviewToken: plugin.reviewToken,
            capabilityGrants: plugin.capabilityGrants, capabilityGrantsByPluginId: plugin.capabilityGrantsByPluginId,
            ...(plugin.riskWarning && { acknowledgeRiskWarning: true }),
          })),
          acknowledgeSkillWarnings: plan.skillReviews.map((skill) => ({
            actionId: skill.actionId, reviewToken: skill.reviewToken, acknowledgeRiskWarning: true,
            ...('path' in skill ? { source: 'bundled', path: skill.path, digest: skill.digest } : { source: 'clawhub', ref: skill.ref }),
          })),
        })
        await gateway.stop()
        if (result.agentId !== receipt.id || (result.status !== 'complete' && !(result.status === 'partial' && result.agentRetained))) {
          throw Error('Native Add did not complete')
        }
        if (result.status === 'partial') {
          receipt.warning = String(result.error?.message || 'OpenClaw needs more setup for this agent.').slice(0, 1000)
        }

        const config = JSON.parse(await readFile(gateway.config, 'utf8'))
        const entry = config.agents?.entries?.[receipt.id]
        if (!entry) throw Error('Missing installed agent')
        const { applyWrites, readFields, plan: planFields, receiveWanted } = await import(pathToFileURL(connector))
        const state = { last: {} }
        receiveWanted(state, setup.wanted)
        applyWrites(config, receipt.id, planFields(config, receipt.id, state), state)
        const path = `agents.entries[${JSON.stringify(receipt.id)}]`
        const patch = join(directory, 'profile-settings.json')
        await writeFile(patch, JSON.stringify([
          { path: `${path}.name`, value: entry.name },
          { path: `${path}.identity`, value: entry.identity },
          { path: `${path}.tts`, value: entry.tts },
        ]))
        await gateway.run('config', 'set', '--batch-file', patch)
        const active = JSON.parse(await readFile(gateway.config, 'utf8'))
        const fields = readFields(active, receipt.id, { last: {} })
        if (Object.entries(setup.wanted.fields).some(([field, desired]) => fields[field] !== desired)) throw Error('Profile settings were not saved')
        receipt.status = result.status
        await writeFile(receiptPath, JSON.stringify(receipt))
        send(res, 200, { result: receipt })
      } catch {
        send(res, 409, { error: receipt.warning || 'Add did not finish. Check this agent in OpenClaw before retrying.', agentId: receipt.id })
      } finally { await dispose(draft, pending) }
    }
    return true
  }
}

module.exports = { nativeTemplatePreview, createGateway, reviewSnapshot }
