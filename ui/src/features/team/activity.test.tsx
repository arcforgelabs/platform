import { renderRoute } from '@/test/render-route'
import { afterEach, expect, it, vi } from 'vitest'

async function switchOrganisation(
  screen: Awaited<ReturnType<typeof renderRoute>>,
  from: string,
  to: string
) {
  const nav = screen.getByRole('button', { name: 'Open navigation' })
  if (nav.elements().length) await nav.click()
  await screen.getByRole('button', { name: from, exact: true }).click()
  await screen.getByRole('menuitem', { name: to }).click()
}
const me = {
  email: 'owner@example.test',
  name: 'Owner',
  accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'owner' }],
}
afterEach(() => {
  vi.unstubAllGlobals()
})
it('shows scoped account activity and supports filtering', async () => {
  const fetcher = vi.fn(async (_url: string) =>
    Response.json({
      activity: [
        {
          by: 'Test owner',
          target: 'Acme',
          action: 'account.rename',
          at: 1700000000000,
        },
      ],
    })
  )
  vi.stubGlobal('fetch', fetcher)
  const s = await renderRoute('/activity', { me, claws: [] })
  await expect.element(s.getByText('Test owner')).toBeVisible()
  expect(fetcher.mock.calls.map((c) => String(c[0]))).toContain(
    '/api/accounts/c7k2mq/activity'
  )
  await s.getByRole('searchbox').fill('absent')
  await expect.element(s.getByText('No matching changes.')).toBeVisible()
})
it('refuses a different organisation without fallback', async () => {
  const fetcher = vi.fn()
  vi.stubGlobal('fetch', fetcher)
  const s = await renderRoute('/activity?account=c11111', { me, claws: [] })
  await expect.element(s.getByText(/Activity is available/)).toBeVisible()
  expect(fetcher).not.toHaveBeenCalled()
})

it('retains the selected organisation between People pages and resets audit search', async () => {
  const second = { id: 'c11111', name: 'West', role: 'admin' }
  const paths: string[] = []
  vi.stubGlobal('fetch', async (path: string) => {
    paths.push(path)
    return Response.json({ activity: [] })
  })
  const s = await renderRoute('/activity', {
    me: { ...me, accounts: [...me.accounts, second] },
    claws: [],
  })
  await s.getByRole('searchbox').fill('old filter')
  await switchOrganisation(s, 'Acme', 'West')
  await expect
    .poll(() => paths.includes('/api/accounts/c11111/activity'))
    .toBe(true)
  await expect.element(s.getByRole('searchbox')).toHaveValue('')
  await expect
    .poll(
      () => document.querySelector('a[href="/team?account=c11111"]') !== null
    )
    .toBe(true)
  expect(paths.some((path) => path.includes('session-activity'))).toBe(false)
})

it('removes session rows when switching from sessions and audit to audit only', async () => {
  const viewer = {
    ...me,
    uid: 'owner',
    accounts: [...me.accounts, { id: 'c11111', name: 'West', role: 'owner' }],
    accountFeatures: {
      c7k2mq: { activity: { agents: [{ id: 'a1', name: 'Scout' }] } },
    },
  }
  vi.stubGlobal('fetch', async (path: string) => {
    if (path === '/api/me') return Response.json(viewer)
    if (path.endsWith('/team'))
      return Response.json({ role: 'owner', boxes: [], members: [] })
    if (path.includes('session-activity'))
      return Response.json({
        sessions: [
          {
            sessionId: 's1',
            agentId: 'a1',
            actor: 'automation',
            memberId: null,
            status: 'completed',
            lastActivity: 1,
          },
        ],
        counts: {},
        observedAt: 1,
        total: 1,
        present: [],
        nextCursor: null,
      })
    return Response.json({ activity: [] })
  })
  const screen = await renderRoute('/activity', { me: viewer, claws: [] })

  const agent = screen.getByRole('combobox', { name: 'Agent' })
  await agent.selectOptions('a1')
  await expect
    .element(screen.getByText('completed', { exact: true }))
    .toBeVisible()
  await switchOrganisation(screen, 'Acme', 'West')
  await expect.element(agent).not.toBeInTheDocument()
  await expect
    .element(screen.getByText('completed', { exact: true }))
    .not.toBeInTheDocument()
  await switchOrganisation(screen, 'West', 'Acme')
  await expect.element(agent).toHaveValue('')
})
