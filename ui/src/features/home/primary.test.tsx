import '@/styles/index.css'
import { renderRoute } from '@/test/render-route'
import { afterEach, expect, it, vi } from 'vitest'
import { demoUsage } from '@/lib/demo-data'

const first = 'c7k2mq'
const second = 'c7k2mr'
const user = 'primary-test'
const key = (kind: string) => JSON.stringify(['home-agent', user, first, kind])
const agents = ['Luna', 'Scout', 'Nova'].map((label, i) => ({
  label,
  name: label.toLowerCase(),
  url: 'https://' + label.toLowerCase() + '.example.test/',
  status: i === 1 ? 'online' : 'offline',
}))
function show(path: string, uid = user, account = first, rows = agents) {
  vi.stubGlobal('fetch', async () => Response.json({}))
  return renderRoute(path, {
    me: {
      uid,
      name: uid,
      email: 'viewer@example.test',
      accounts: [{ id: account, name: 'Test', role: 'member' }],
    },
    claws: rows.map((c) => ({ ...c, account })),
    backups: [],
    usage: demoUsage,
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.removeItem(key('primary'))
  localStorage.removeItem(key('recent'))
})

it('keeps a primary agent ahead of recent opens and scoped to one viewer and account', async () => {
  const list = await show('/agents')
  await list.getByRole('button', { name: 'More for Luna' }).click()
  await list.getByRole('menuitem', { name: 'Set as primary' }).click()
  expect(localStorage.getItem(key('primary'))).toBe('luna')
  await list.unmount()
  localStorage.setItem(key('recent'), 'nova')
  for (const [uid, org, name] of [
    [user, first, 'Luna'],
    ['different-user', first, 'Scout'],
    [user, second, 'Scout'],
  ]) {
    const home = await show('/', uid, org)
    await expect.element(home.getByRole('heading', { name })).toBeVisible()
    await home.unmount()
  }
  const again = await show('/agents')
  await again.getByRole('button', { name: 'More for Luna' }).click()
  await again.getByRole('menuitem', { name: 'Remove primary' }).click()
  expect(localStorage.getItem(key('primary'))).toBeNull()
})

it('skips missing and archived choices before falling back to online or first available', async () => {
  localStorage.setItem(key('primary'), 'luna')
  localStorage.setItem(key('recent'), 'nova')
  const archived = { ...agents[0], archive: 'archived' }
  for (const [rows, name] of [
    [[archived, agents[1], agents[2]], 'Nova'],
    [[archived, agents[1]], 'Scout'],
    [[{ ...agents[0], name: 'other', label: 'Other' }], 'Other'],
  ] as const) {
    const home = await show('/', user, first, [...rows])
    await expect.element(home.getByRole('heading', { name })).toBeVisible()
    await home.unmount()
  }
})
