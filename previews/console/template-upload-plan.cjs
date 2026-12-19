const { pathToFileURL } = require('node:url')
async function main() {
  const [sdk, port] = process.argv.slice(2)
  const { callGatewayFromCli } = await import(pathToFileURL(sdk).href)
  const chunks = []
  for await (const chunk of process.stdin) chunks.push(chunk)
  const plan = await callGatewayFromCli('templates.add.plan', {
    port, expectUrl: 'ws://127.0.0.1:' + port, timeout: '120000', json: true,
  }, JSON.parse(Buffer.concat(chunks)), { progress: false, scopes: ['operator.admin'] })
  process.stdout.write(JSON.stringify(plan))
}
main().catch(() => { process.exitCode = 1 })
