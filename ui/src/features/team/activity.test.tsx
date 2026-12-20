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
