const { createHash } = require('node:crypto')
const { readFile } = require('node:fs/promises')
const { join } = require('node:path')
const { DatabaseSync } = require('node:sqlite')
const { profileTemplate } = require('./profile-template-draft.ts')
const voices = require('./profile-voices.json')

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const stockAvatar = /^\/profile-images\/(harbor-crab|orange-octopus|beacon-robot|copper-woodcut|arcade-plasma)-openclaw\.png$/
const pngSignature = Buffer.from('89504e470d0a1a0a', 'hex')
const maxImageBytes = 2 * 1024 * 1024

function normalizeProfile(profile) {
  const voice = voices.find(({ id }) => id === profile?.voice)
  const source = profile?.source
  if (source && (!/^@[a-z0-9-]{1,64}\/[a-z0-9-]{1,101}$/.test(source.ref) ||
    !/^[\w.+-]{1,64}$/.test(source.version))) return
  if (!voice || typeof profile.name !== 'string' || profile.name !== profile.name.trim() ||
    !/^[^\p{Cc}\p{Cf}\p{Zl}\p{Zp}]{1,64}$/u.test(profile.name) ||
    typeof profile.soul !== 'string' || !profile.soul.trim() || profile.soul.length > (source ? 32_000 : 1000)) return
  const fields = ['creature', 'vibe', 'emoji', 'summary']
  if (!fields.every((key) => typeof profile.identity?.[key] === 'string' && profile.identity[key].length <= 256)) return
  const avatar = profile.avatar
  if (!avatar || !['id', 'card', 'thumbnail', 'openClaw'].every((key) => typeof avatar[key] === 'string')) return
  const customize = profile.customize
  if (customize && (typeof customize.sandboxAll !== 'boolean' || !Array.isArray(customize.tools) ||
    customize.tools.length > 12 || !customize.tools.every((tool) =>
      ['skill', 'plugin'].includes(tool?.kind) && typeof tool.ref === 'string' &&
      /^@[a-z0-9][a-z0-9-]{0,63}\/[a-z0-9][a-z0-9-]{0,100}$/.test(tool.ref) &&
      typeof tool.version === 'string' && /^\d[\w.+-]{0,63}$/.test(tool.version) &&
      typeof tool.label === 'string' && tool.label.length <= 120))) return
  return {
    name: profile.name,
    soul: profile.soul,
    identity: Object.fromEntries(fields.map((key) => [key, profile.identity[key]])),
    voice: voice.id,
    avatar: { id: avatar.id, card: avatar.card, thumbnail: avatar.thumbnail, openClaw: avatar.openClaw },
    ...(source && { source: { ref: source.ref, version: source.version, soulEdited: source.soulEdited === true || undefined,
      includes: Array.isArray(source.includes) ? source.includes.filter((item) => typeof item === 'string' && item.length <= 64).slice(0, 4) : undefined } }),
    ...(customize && { customize: { sandboxAll: customize.sandboxAll,
      tools: customize.tools.map(({ kind, ref, version, label, icon }) => ({
        kind, ref, version, label,
        icon: typeof icon === 'string' && /^\/api\/preview\/clawhub-tool-icons\/[a-f0-9]{64}$/.test(icon) ? icon : undefined,
      })) } }),
  }
}

function decode(input) {
  if (typeof input !== 'string' || input.length > Math.ceil(maxImageBytes / 3) * 4 ||
    !/^[A-Za-z0-9+/]+={0,2}$/.test(input)) return
  const bytes = Buffer.from(input, 'base64')
  if (bytes.length <= maxImageBytes && bytes.toString('base64') === input) return bytes
}

function isPng(bytes) {
  return bytes?.length >= 33 && bytes.subarray(0, 8).equals(pngSignature) && bytes.toString('ascii', 12, 16) === 'IHDR'
}

function rasterType(bytes) {
  if (isPng(bytes)) return 'image/png'
  if (bytes.length >= 13 && /^GIF8[79]a$/.test(bytes.toString('ascii', 0, 6))) return 'image/gif'
  if (bytes.length >= 20 && bytes.toString('ascii', 0, 4) === 'RIFF' && bytes.toString('ascii', 8, 12) === 'WEBP') return 'image/webp'
}

async function readJson(req, limit) {
  let size = 0
  const chunks = []
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    size += chunk.length
    if (size > limit) {
      req.resume()
      throw new RangeError()
    }
    chunks.push(chunk)
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8'))
}

function json(res, status, data) {
  res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' })
  res.end(JSON.stringify(data))
}

function profileLibraryPreview({ origin, account, publicRoot }) {
  const database = new DatabaseSync(process.env.ARCFORGE_PROFILE_LIBRARY_DB ?? join(__dirname, 'profile-library-preview.sqlite'))
  database.exec(`PRAGMA busy_timeout = 4000;
    CREATE TABLE IF NOT EXISTS profile_uploads (
      account TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL, card BLOB NOT NULL, avatar BLOB NOT NULL,
      PRIMARY KEY (account, id)
    );
    CREATE TABLE IF NOT EXISTS profile_templates (
      account TEXT NOT NULL, id TEXT NOT NULL, profile TEXT NOT NULL, files TEXT NOT NULL,
      avatar BLOB NOT NULL, saved_at INTEGER NOT NULL, PRIMARY KEY (account, id)
    );`)

  const base = `/api/accounts/${account}`
  const uploads = `${base}/profile-uploads`
  const templates = `${base}/agent-templates`
  const findUpload = database.prepare('SELECT kind, card, avatar FROM profile_uploads WHERE account = ? AND id = ?')

  async function readAvatar(source) {
    if (typeof source !== 'string') return
    if (stockAvatar.test(source)) return readFile(join(publicRoot, source))
    if (!source.startsWith(`${uploads}/`) || !source.endsWith('/openclaw')) return
    const id = source.slice(uploads.length + 1, -'/openclaw'.length)
    if (uuid.test(id)) return findUpload.get(account, id)?.avatar
  }

  function canonicalAvatar(avatar) {
    if (stockAvatar.test(avatar.openClaw)) {
      const stem = avatar.openClaw.slice(0, -'-openclaw.png'.length)
      return { id: `starter-${stem.split('/').at(-1)}`, card: `${stem}-card.webp`, thumbnail: `${stem}-small.webp`, openClaw: avatar.openClaw }
    }
    const id = avatar.id
    if (!uuid.test(id) || avatar.openClaw !== `${uploads}/${id}/openclaw`) return
    return { id, card: `${uploads}/${id}/card`, thumbnail: `${uploads}/${id}/card`, openClaw: `${uploads}/${id}/openclaw` }
  }

  async function handle(req, res, url) {
    const path = url.pathname
    if (path !== templates && path !== uploads && !path.startsWith(`${uploads}/`)) return false
    if (req.headers.host !== new URL(origin).host || (req.method === 'POST' && req.headers.origin !== origin)) {
      json(res, 403, { error: 'Open the local preview and try again.' })
      return true
    }
    if (req.method === 'GET' && path === templates) {
      const rows = database.prepare('SELECT id, profile FROM profile_templates WHERE account = ? ORDER BY saved_at DESC').all(account)
      json(res, 200, { templates: rows.map(({ id, profile }) => ({ id, profile: JSON.parse(profile) })) })
      return true
    }
    if (req.method === 'GET' && path.startsWith(`${uploads}/`)) {
      const [id, format, extra] = path.slice(uploads.length + 1).split('/')
      const row = !extra && uuid.test(id) && ['card', 'openclaw'].includes(format) && findUpload.get(account, id)
      if (!row) json(res, 404, { error: 'Picture not found.' })
      else {
        res.writeHead(200, {
          'content-type': format === 'card' ? row.kind : 'image/png',
          'x-content-type-options': 'nosniff', 'content-security-policy': "default-src 'none'; sandbox",
          'cross-origin-resource-policy': 'same-origin', 'cache-control': 'private, max-age=86400',
        })
        res.end(format === 'card' ? row.card : row.avatar)
      }
      return true
    }
    if (req.method !== 'POST' || (path !== uploads && path !== templates)) {
      json(res, 405, { error: 'Method unavailable.' })
      return true
    }
    if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
      json(res, 415, { error: 'Expected JSON.' })
      return true
    }

    try {
      const input = await readJson(req, path === templates ? 256 * 1024 : 3 * maxImageBytes)
      if (path === uploads) {
        const avatar = decode(input?.avatar)
        const card = input?.card ? decode(input.card) : avatar
        const kind = card && rasterType(card)
        if (!uuid.test(input?.id) || !isPng(avatar) || avatar.readUInt32BE(16) !== 256 ||
          avatar.readUInt32BE(20) !== 256 || !kind) json(res, 400, { error: 'Choose a valid picture.' })
        else {
          database.prepare('INSERT OR IGNORE INTO profile_uploads VALUES (?, ?, ?, ?, ?)').run(account, input.id, kind, card, avatar)
          json(res, 201, { image: canonicalAvatar({ id: input.id, openClaw: `${uploads}/${input.id}/openclaw` }) })
        }
      } else {
        const profile = normalizeProfile(input?.profile)
        const image = profile && canonicalAvatar(profile.avatar)
        const avatar = image && await readAvatar(image.openClaw)
        if (!avatar) json(res, 400, { error: 'Choose a valid profile and picture.' })
        else {
          profile.avatar = image
          const record = JSON.stringify(profile)
          const id = createHash('sha256').update(record).digest('hex').slice(0, 24)
          const template = profileTemplate(id, profile)
          database.prepare(`INSERT INTO profile_templates VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (account, id) DO UPDATE SET files = excluded.files, avatar = excluded.avatar`)
            .run(account, id, record, JSON.stringify(template.files), avatar, Date.now())
          json(res, 201, { id })
        }
      }
    } catch (error) {
      const status = error instanceof RangeError ? 413 : error instanceof SyntaxError ? 400 : 500
      json(res, status, { error: status === 413 ? 'This file is too large.' : 'Could not save. Try again.' })
    }
    return true
  }

  return { handle, readAvatar }
}

module.exports = { profileLibraryPreview }
