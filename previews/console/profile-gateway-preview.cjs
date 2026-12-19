const { execFile } = require('node:child_process')
const { mkdir, readFile, writeFile } = require('node:fs/promises')
const { homedir } = require('node:os')
const { dirname, join, resolve } = require('node:path')
const { pathToFileURL } = require('node:url')
const { promisify } = require('node:util')
const { profileTemplate } = require('./profile-template-draft.ts')
const voices = require('./profile-voices.json')

const run = promisify(execFile)
const buildRoot = join(__dirname, 'profile-gateway-builds')
const cli = process.env.ARCFORGE_PREVIEW_OPENCLAW ??
  join(process.env.APPDATA ?? homedir(), 'npm', 'node_modules', 'openclaw', 'openclaw.mjs')
const connector = process.env.ARCFORGE_PREVIEW_CONNECTOR ??
  join(homedir(), '.codex/worktrees/gateway-profile-voice/platform/extensions/connector/lib/sync.js')
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const asset = /^\/profile-images\/(harbor-crab|orange-octopus|beacon-robot|copper-woodcut|arcade-plasma)-openclaw\.png$/
const label = /^[^\p{Cc}\p{Cf}\p{Zl}\p{Zp}]{1,64}$/u

async function parseInput(input, readAvatar) {
  const { draft, profile } = input ?? {}
  const voice = voices.find(({ id }) => id === profile?.voice)
  if (typeof draft !== 'string' || !uuid.test(draft) || !voice ||
      typeof profile.name !== 'string' || profile.name !== profile.name.trim() || !label.test(profile.name) ||
      typeof profile.soul !== 'string' || profile.soul.length > (profile.source ? 32_000 : 1000) ||
      !['creature', 'vibe', 'emoji', 'summary'].every((key) =>
        typeof profile.identity?.[key] === 'string' && profile.identity[key].length <= 256)) return
  const avatar = profile.avatar && await readAvatar(profile.avatar.openClaw)
  if (profile.avatar && !avatar) return
  return { draft, template: profileTemplate(draft, profile), voice: voice.speakerVoice, avatar }
}

function json(res, status, data) {
  res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' })
  res.end(JSON.stringify(data))
}

async function buildProfile({ draft, template, voice, avatar }) {
  const stateDir = join(buildRoot, draft)
  const packageDir = join(stateDir, 'template')
  const workspace = join(stateDir, 'agent-workspace')
  const configPath = join(stateDir, 'openclaw.json')
  // The preview must never read a workstation or production gateway's config.
  await mkdir(stateDir, { recursive: true })
  await writeFile(configPath, JSON.stringify({ gateway: { mode: 'local', bind: 'loopback' } }), { flag: 'wx' })
    .catch((err) => { if (err.code !== 'EEXIST') throw err })
  const env = Object.fromEntries(
    ['PATH', 'SystemRoot', 'TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA', 'OPENAI_SPEECH_API_KEY']
      .flatMap((key) => process.env[key] ? [[key, process.env[key]]] : [])
  )
  Object.assign(env, { OPENCLAW_HOME: stateDir, OPENCLAW_STATE_DIR: stateDir, OPENCLAW_CONFIG_PATH: configPath })
  const openclaw = (...args) => run(process.execPath, [cli, ...args], { env, windowsHide: true, timeout: 45_000 })
  const readConfig = async () => JSON.parse(await readFile(configPath, 'utf8'))
  let entry = (await readConfig()).agents?.entries?.[template.id]
  if (!entry) {
    for (const [path, content] of Object.entries(template.files)) {
      const target = join(packageDir, path)
      await mkdir(dirname(target), { recursive: true })
      await writeFile(target, content)
    }
    for (const { path } of template.assets) {
      const target = join(packageDir, path)
      await mkdir(dirname(target), { recursive: true })
      await writeFile(target, avatar)
    }
    await openclaw('templates', 'add', packageDir, '--workspace', workspace, '--json')
  }
  const config = await readConfig()
  entry = config.agents?.entries?.[template.id]
  if (!entry || resolve(entry.workspace) !== workspace) throw new Error('Template agent did not match the build')
  const { applyWrites, readFields } = await import(pathToFileURL(connector))
  const plan = { writes: [['agent.voice', voice]], results: {} }
  applyWrites(config, template.id, plan, { last: {} })
  if (plan.results['agent.voice'] !== 'applied') throw new Error('Unsupported voice')
  const patch = join(stateDir, 'voice-config.json')
  await writeFile(patch, JSON.stringify([
    { path: `agents.entries[${JSON.stringify(template.id)}].tts`, value: entry.tts },
  ]))
  await openclaw('config', 'set', '--batch-file', patch)
  const active = await readConfig()
  if (readFields(active, template.id, { last: {} })['agent.voice'] !== voice) throw new Error('Voice write did not stick')
  return { id: template.id, fields: { 'agent.voice': voice } }
}

function profileGatewayPreview({ origin, publicRoot, readAvatar = (source) =>
  typeof source === 'string' && asset.test(source) ? readFile(join(publicRoot, source)) : undefined,
}) {
  let building = false
  return async (req, res) => {
    if (req.method !== 'POST') return json(res, 405, { error: 'Use the setup page to build an agent.' })
    if (req.headers.origin !== origin || req.headers.host !== new URL(origin).host)
      return json(res, 403, { error: 'Open the local preview to build an agent.' })
    if (req.headers['content-type']?.split(';')[0] !== 'application/json')
      return json(res, 415, { error: 'Expected JSON.' })
    let input
    try {
      let body = ''
      for await (const part of req.iterator({ destroyOnReturn: false })) {
        body += part
        if (body.length > 256 * 1024) {
          req.resume()
          return json(res, 413, { error: 'Profile is too large.' })
        }
      }
      const bodyJson = JSON.parse(body)
      if (bodyJson?.profile?.source) return json(res, 409, { error: 'Review this ClawHub release before adding it.' })
      if (bodyJson?.profile?.customize?.tools?.length || bodyJson?.profile?.customize?.sandboxAll) {
        return json(res, 409, { error: 'Added tools and sandbox access need a Gateway review.' })
      }
      input = await parseInput(bodyJson, readAvatar)
    } catch {
      return json(res, 400, { error: 'Invalid profile.' })
    }
    if (!input) return json(res, 400, { error: 'Invalid profile or voice.' })
    if (building) return json(res, 409, { error: 'A build is already running. Try again shortly.' })
    building = true
    try {
      return json(res, 200, await buildProfile(input))
    } catch {
      return json(res, 500, { error: 'Could not finish the local OpenClaw build.' })
    } finally {
      building = false
    }
  }
}

module.exports = { profileGatewayPreview }
