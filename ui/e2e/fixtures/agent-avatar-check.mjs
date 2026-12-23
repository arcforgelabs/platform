import assert from 'node:assert/strict'
import { chromium } from 'playwright'

assert.equal(process.argv[2], '--run')
const browser = await chromium.launch()
const page = await browser.newPage()
const base =
  process.env.FULL_LAB !== '0'
    ? 'http://127.0.0.1:32886'
    : 'http://127.0.0.1:32888'
page.setDefaultTimeout(20000)
const list = async () =>
  (await (await page.request.get(base + '/api/me/claws')).json()).claws
const get = (rows, id) => rows.find((c) => c.name === id).appearance
async function change(id) {
  await page.goto(base + '/agents')
  await page.getByRole('button', { name: 'More for Nova' }).click()
  await page.getByRole('menuitem', { name: 'Avatar' }).click()
  const dialog = page.getByRole('dialog')
  const response = page.waitForResponse((r) =>
    r.url().endsWith('/bnv789/avatar')
  )
  if (id) {
    await dialog
      .getByRole('button', { name: new RegExp('^' + id + '$', 'i') })
      .click()
  } else {
    const image = await page
      .locator('img[src="/lobsterdex/bee.svg"]')
      .last()
      .screenshot()
    await dialog
      .locator('input[type=file]')
      .setInputFiles({ name: 'bee.png', mimeType: 'image/png', buffer: image })
    await dialog.getByRole('button', { name: 'Use image' }).click()
  }
  const result = await response
  console.log(id || 'upload', result.status())
  assert.equal(result.status(), 200)
  const { avatar } = await result.json()
  await dialog.waitFor({ state: 'hidden' })
  await page.reload()
  const rows = await list()
  assert.equal(get(rows, 'bnv789').illustration, id || undefined)
  if (!id) assert.ok(get(rows, 'bnv789').avatar === avatar)
  const [popup] = await Promise.all([
    page.waitForEvent('popup'),
    page.getByRole('link', { name: 'Open Nova' }).click(),
  ])
  await popup.waitForFunction(
    () =>
      location.pathname === '/chat/bnv789' &&
      !location.hash &&
      document.body.innerText.includes('Message Nova')
  )
  await popup.waitForFunction(
    async (url) => {
      for (const image of document.images) {
        if (!image.complete || !image.naturalWidth) continue
        if (image.src === url) return true
        if (image.src.startsWith('blob:')) {
          const blob = await (await fetch(image.src)).blob()
          const source = await new Promise((resolve) => {
            const reader = new FileReader()
            reader.onload = () => resolve(reader.result)
            reader.readAsDataURL(blob)
          })
          if (source === url) return true
        }
      }
      return false
    },
    avatar,
    { timeout: 8000 }
  )
  console.log('Verified actual OpenClaw image')
  await popup.close()
}
try {
  const before = await list()
  assert.equal(
    get(before, 'bnv789').palette,
    'watermelon',
    'Requires seeded Nova'
  )
  assert.ok(!get(before, 'bnv789').avatar, 'Keep custom avatars intact')
  await change('gold')
  await change(null)
  await change('watermelon')
  assert.deepEqual(get(await list(), 'bef456'), get(before, 'bef456'))
} finally {
  await browser.close()
}
