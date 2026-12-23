import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const base =
  process.env.FULL_LAB === '1'
    ? 'http://127.0.0.1:32886'
    : 'http://127.0.0.1:32888'
assert.deepEqual(
  process.argv.slice(2),
  ['--run'],
  'Use --run on an idle synthetic Agents lab'
)
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1459, height: 1094 } })
page.setDefaultTimeout(18000)
const labelPath = '/api/claws/bnv789/label'
const list = async () =>
  (await (await page.request.get(base + '/api/me/claws')).json()).claws
const name = (rows, id) => rows.find((c) => c.name === id).label
const rename = async (from, to) => {
  await page.getByRole('button', { name: 'More for ' + from }).click()
  await page.getByRole('menuitem', { name: 'Rename' }).click()
  const input = page.getByRole('textbox', { name: 'Name of ' + from })
  await input.fill(to)
  const done = page.waitForResponse(
    (r) => r.url().endsWith(labelPath) && r.request().method() === 'PUT'
  )
  await input.press('Enter')
  const response = await done
  console.log('Rename response', response.status())
  assert.equal(response.status(), 200)
  await page.getByRole('button', { name: 'More for ' + to }).waitFor()
}
const next = 'Nova Lab'
try {
  await page.goto(base + '/agents')
  const before = await list()
  assert.equal(name(before, 'bnv789'), 'Nova')
  assert.equal(
    (await page.request.get(base + '/api/preview/open/bnv789')).status(),
    403
  )
  try {
    await rename('Nova', next)
    await page.reload()
    const rows = await list()
    assert.equal(name(rows, 'bnv789'), next)
    assert.equal(name(rows, 'bef456'), name(before, 'bef456'))
    const [popup] = await Promise.all([
      page.waitForEvent('popup'),
      page.getByRole('link', { name: 'Open ' + next, exact: true }).click(),
    ])
    await popup
      .waitForFunction(
        () =>
          location.pathname === '/chat/bnv789' &&
          !location.hash &&
          document.body.innerText.includes('Message Nova Lab'),
        undefined,
        { timeout: 18000 }
      )
      .catch(async () => {
        throw Error('Check gateway chat identity')
      })
    console.log(
      'Verified authenticated OpenClaw chat for renamed agent and unchanged sibling'
    )
  } finally {
    if (name(await list(), 'bnv789') === next) {
      await page.goto(base + '/agents')
      await rename(next, 'Nova')
      assert.equal(name(await list(), 'bnv789'), 'Nova')
      console.log('Restored Nova')
    }
  }
} finally {
  await browser.close()
}
