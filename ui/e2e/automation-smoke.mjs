// Synthetic, loopback-only automation. The model can pick visible labels, never code or URLs.
import assert from 'node:assert/strict'
import { once } from 'node:events'
import { readFile, writeFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import { chromium } from 'playwright'

const pages = new Map([
  ['/', '<a href="/archive">Archive</a><a href="/reports">Reports</a>'],
  [
    '/reports',
    '<a href="/previous">Previous inventory</a><a href="/latest">Latest inventory</a>',
  ],
  [
    '/latest',
    '<a href="/notes">Notes</a><a href="/inventory.csv">Download CSV</a>',
  ],
])
const csv = 'sku,units\nG5,2\nB3,12\nA2,2\nH9,100\nZ1,0\n'
const server = createServer((req, res) => {
  if (req.url === '/inventory.csv') {
    res.writeHead(200, {
      'Content-Type': 'text/csv',
      'Content-Disposition': 'attachment; filename="inventory.csv"',
    })
    return res.end(csv)
  }
  if (!pages.has(req.url)) return res.writeHead(404).end()
  res.writeHead(200, { 'Content-Type': 'text/html' })
  res.end(pages.get(req.url))
})
const [plan, output] = process.argv.slice(2)
const actions = plan ? JSON.parse(plan) : null
if (actions) assert.equal(actions.length, 3)
const browser = await chromium.launch({ channel: 'chrome' })
try {
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const page = await browser.newPage()
  const origin = 'http://127.0.0.1:' + server.address().port
  await page.route('**/*', (route) =>
    new URL(route.request().url()).origin === origin
      ? route.continue()
      : route.abort()
  )
  await page.goto(origin)
  for (const [index, path] of [...pages.keys()].entries()) {
    assert.equal(page.url(), origin + path)
    const options = await page.getByRole('link').allTextContents()
    console.log(path, options)
    if (!actions) break
    assert.ok(options.includes(actions[index]))
    const link = page.getByRole('link', { name: actions[index], exact: true })
    if (index < 2) {
      await link.click()
      continue
    }
    const [download] = await Promise.all([
      page.waitForEvent('download', { timeout: 5000 }),
      link.click(),
    ])
    assert.equal(download.suggestedFilename(), 'inventory.csv')
    const data = await readFile(await download.path(), 'utf8')
    assert.equal(data, csv)
    console.log(data)
    if (output) {
      const [header, ...rows] = data.trim().split('\n')
      const units = (row) => Number(row.split(',')[1])
      rows.sort((a, b) => units(b) - units(a) || a.localeCompare(b))
      assert.deepEqual(
        JSON.parse(output),
        rows.map((r) => r.split(',')[0])
      )
      await writeFile(
        'inventory-sorted.csv',
        [header, ...rows, ''].join('\n'),
        { flag: 'wx' }
      )
      console.log('Verified all rows and wrote inventory-sorted.csv')
    }
  }
} finally {
  server.close()
  await browser.close()
}
