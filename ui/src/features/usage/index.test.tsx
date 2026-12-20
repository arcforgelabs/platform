import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { demoUsage } from '@/lib/demo-data'

describe('Usage page', () => {
  it('leads with the included plan used, breakdown on a tap', async () => {
    const s = await renderRoute('/usage', { usage: demoUsage })
    await expect.element(s.getByText('$42.10')).toBeVisible()
    await expect.element(s.getByText('of $100.00 used')).toBeVisible()
    await expect
      .element(s.getByRole('meter', { name: 'Included plan used' }))
      .toHaveAttribute('aria-valuenow', '42')
    await expect.element(s.getByText('Sam Ortiz')).not.toBeInTheDocument()

    await userEvent.click(s.getByRole('button', { name: 'Breakdown' }))
    await expect.element(s.getByText('Sam Ortiz')).toBeVisible()
  })
})

describe('Usage page before usage is connected', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('never reports zero when spend is unavailable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json({}, { status: 404 }))
    )
    const s = await renderRoute('/usage', { claws: [] })
    await expect
      .element(s.getByText('Organisation spend is available to owners.'))
      .toBeVisible()
    expect(s.getByRole('meter').elements()).toHaveLength(0)
  })
  it('reads recorded days for the selected period and account', async () => {
    const paths: string[] = []
    vi.stubGlobal('fetch', async (url: string) => {
      paths.push(url)
      return url === '/api/usage'
        ? Response.json({}, { status: 404 })
        : Response.json({
            currency: 'AUD',
            days: [{ date: '2026-11-15', computerCents: 1050, pending: true }],
            more: false,
          })
    })
    const s = await renderRoute('/usage', {
      claws: [],
      me: {
        email: 'owner@example.test',
        accounts: [{ id: 'c7k2mq', role: 'owner', name: 'Acme' }],
      },
    })
    await expect
      .element(s.getByText(/in recorded charges/))
      .toHaveTextContent('$10.50')
    await s.getByRole('tab', { name: 'Last 7 days' }).click()
    await expect
      .poll(() => paths)
      .toContain('/api/accounts/c7k2mq/spend?range=7')
  })
})
