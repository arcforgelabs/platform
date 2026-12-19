const { existsSync, readFileSync, readdirSync } = require('node:fs')
const { join, dirname } = require('node:path')
const root = join(dirname(process.env.ARCFORGE_PREVIEW_OPENCLAW ?? join(process.env.APPDATA, 'npm/node_modules/openclaw/openclaw.mjs')), 'dist/extensions')
const managed = [
  ['arcforgelabs-connector', 'Arc Forge Connector', 'Keeps this agent in sync with the platform console.'],
  ['arcforgelabs-robo-local-browser', 'Linux Desktop Browser', 'Browser access on the managed Linux desktop.'],
  ['diagnostics-otel', 'Diagnostics OpenTelemetry', 'Reports box health and performance metrics.'],
  ['knowledge', 'Knowledge', 'Manages the agent’s memory and search.'],
  ['lossless-claw', 'Lossless Context Management', 'Maintains conversation context across sessions.'],
  ['parallel', 'Parallel', 'Provides web search for the agent.'],
]
const plugins = new Map()
for (const directory of readdirSync(root)) {
  const path = join(root, directory, 'openclaw.plugin.json')
  if (!existsSync(path)) continue
  const manifest = JSON.parse(readFileSync(path))
  if (!manifest.enabledByDefault && !managed.some(([id]) => id === manifest.id)) continue
  const pkgPath = join(root, directory, 'package.json')
  const pkg = existsSync(pkgPath) ? JSON.parse(readFileSync(pkgPath)) : {}
  plugins.set(manifest.id, { id: manifest.id, label: manifest.name || directory, description: manifest.description || pkg.description,
    ref: pkg.name, version: pkg.version, source: 'OpenClaw', iconFile: existsSync(join(root, directory, 'assets/icon.png')) ? join(root, directory, 'assets/icon.png') : undefined })
}
for (const [id, label, description] of managed) {
  plugins.set(id, { id, label, description, ...plugins.get(id), source: 'Managed box', required: id === 'arcforgelabs-connector' })
}
module.exports = [...plugins.values()].sort((a,b) => a.label.localeCompare(b.label))
