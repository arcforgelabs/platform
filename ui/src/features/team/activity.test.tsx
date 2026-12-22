import { renderRoute } from '@/test/render-route'
import { afterEach, expect, it, vi } from 'vitest'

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
  await s
    .getByRole('combobox', { name: 'Organisation' })
    .selectOptions(second.id)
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
