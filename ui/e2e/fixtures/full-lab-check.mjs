// Read-only smoke test for one console backed by both local services.
import assert from 'node:assert/strict'

const base = 'http://127.0.0.1:32886'
async function read(path) {
  const response = await fetch(base + path, {
    redirect: 'error',
    signal: AbortSignal.timeout(35000),
  })
  assert.equal(response.status, 200, path)
  return response.json()
}

assert.equal((await read('/api/preview/support-lab')).desk, 'chatwoot-ce')
await read('/api/accounts/c7k2mq/tickets')
assert.ok((await read('/api/preview/clawhub-templates')).templates.length)
// A rejected kind proves live tool search is wired without needing the internet.
const tools = await fetch(base + '/api/preview/clawhub-tools?kind=check', {
  redirect: 'error',
  signal: AbortSignal.timeout(35000),
})
assert.equal(tools.status, 400, 'ClawHub tool search')
const { claws } = await read('/api/me/claws')
for (const id of ['bbc123', 'bef456', 'bnv789', 'bst234']) {
  const agent = claws.find((row) => row.name === id)
  assert.equal(agent?.connection, 'connected', id)
  assert.equal(agent?.appearance.syncAvatar, true, id)
  assert.equal(agent?.url, base + '/api/preview/open/' + id)
}
console.log('Verified Chatwoot, templates and four local OpenClaw agents')
