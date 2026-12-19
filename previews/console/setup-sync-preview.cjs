const { DatabaseSync } = require('node:sqlite')
const { join } = require('node:path')
const voices = require('./profile-voices.json')

const draftId = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const templateRef = /^@[a-z0-9][a-z0-9-]{0,63}\/[a-z0-9][a-z0-9-]{0,100}$/
const releaseVersion = /^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[\da-z.-]+)?(?:\+[\da-z.-]+)?$/i
const agentName = /^[^\p{Cc}\p{Cf}\p{Zl}\p{Zp}]{1,64}$/u

function setupSyncPreview({ origin, account }) {
  const database = new DatabaseSync(process.env.ARCFORGE_PROFILE_LIBRARY_DB ?? join(__dirname, 'profile-library-preview.sqlite'))
  database.exec(`PRAGMA busy_timeout=4000;
    CREATE TABLE IF NOT EXISTS preview_setup_wanted (
      account TEXT NOT NULL, draft TEXT NOT NULL, version INTEGER NOT NULL, payload TEXT NOT NULL,
      PRIMARY KEY (account, draft)
    );`)
  const load = database.prepare('SELECT version, payload FROM preview_setup_wanted WHERE account = ? AND draft = ?')
  const write = database.prepare(`INSERT INTO preview_setup_wanted VALUES (?, ?, 1, ?)
    ON CONFLICT (account, draft) DO UPDATE SET version = version + 1, payload = excluded.payload
    WHERE payload <> excluded.payload`)
  const prefix = `/api/accounts/${account}/agent-setup/`

  function read(draft) {
    const state = load.get(account, draft)
    if (!state) return
    const { template, fields, setup } = JSON.parse(state.payload)
    return { template, wanted: { contract: 2, version: state.version, fields }, ...(setup && { setup }) }
  }

  async function handle(req, res, url) {
    if (!url.pathname.startsWith(prefix)) return false
    function send(status, data) {
      res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(JSON.stringify(data))
      return true
    }
    const draft = url.pathname.slice(prefix.length)
    if (!draftId.test(draft)) return send(400, { error: 'Invalid setup draft.' })
    if (req.headers.host !== new URL(origin).host) return send(403, { error: 'Open the local preview to continue.' })
    if (req.method === 'GET') return send(200, { setup: read(draft) ?? null })
    if (req.method !== 'PUT') return send(405, { error: 'Use the setup page.' })
    if (req.headers.origin !== origin) return send(403, { error: 'Open the local preview to continue.' })
    if (req.headers['content-type']?.split(';')[0] !== 'application/json') return send(415, { error: 'Expected JSON.' })
    try {
      let body = ''
      for await (const chunk of req.iterator({ destroyOnReturn: false })) {
        body += chunk
        if (body.length > 4096) { req.resume(); return send(413, { error: 'Setup choices are too large.' }) }
      }
      const { template, fields } = JSON.parse(body)
      const name = fields?.['agent.name']
      const voice = fields?.['agent.voice']
      if (typeof template?.ref !== 'string' || !templateRef.test(template.ref) ||
          typeof template.version !== 'string' || template.version.length > 64 || !releaseVersion.test(template.version) ||
          typeof name !== 'string' || name !== name.trim() || !agentName.test(name) ||
          !voices.some(({ speakerVoice }) => speakerVoice === voice)) {
        return send(400, { error: 'Check the template, name, and voice.' })
      }
      // Keep the native package selection separate from the fields the connector may reconcile.
      write.run(account, draft, JSON.stringify({ template: { ref: template.ref, version: template.version }, fields: {
        'agent.name': name, 'agent.voice': voice,
      } }))
      return send(200, { setup: read(draft) })
    } catch { return send(400, { error: 'Could not save these setup choices.' }) }
  }

  return { handle, read }
}

module.exports = { setupSyncPreview, draftId }
