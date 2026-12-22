import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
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
  it('never substitutes another owned organisation for the sidebar account', async () => {
    const requests: string[] = []
    vi.stubGlobal('fetch', async (url: string) => {
      requests.push(url)
      return Response.json({}, { status: 404 })
    })
    const s = await renderRoute('/usage', {
      claws: [],
      me: {
        email: 'member@example.test',
        accounts: [
          { id: 'c7k2mq', role: 'member', name: 'Acme' },
          { id: 'c9zzzz', role: 'owner', name: 'Other Co' },
        ],
      },
    })
    await expect
      .element(s.getByText('Organisation spend is available to owners.'))
      .toBeVisible()
    expect(requests.some((url) => url.includes('/accounts/c9zzzz/'))).toBe(
      false
    )
    await s.router.navigate({ to: '/usage', search: { account: 'c9zzzz' } })
    await expect
      .poll(() =>
        requests.some((url) => url.includes('/accounts/c9zzzz/billing/usage'))
      )
      .toBe(true)
  })
  it('reads recorded days for the selected period and account', async () => {
    const paths: string[] = []
    vi.stubGlobal('fetch', async (url: string) => {
      paths.push(url)
      return url === '/api/usage' || url.includes('/billing/')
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
        accounts: [
          { id: 'c7k2mq', role: 'owner', name: 'Acme' },
          { id: 'c9zzzz', role: 'owner', name: 'Other Co' },
        ],
      },
    })
    await expect
      .element(s.getByRole('definition').filter({ hasText: '$10.50' }))
      .toHaveTextContent('$10.50')
    expect(
      s.getByRole('combobox', { name: 'Organisation' }).elements()
    ).toHaveLength(0)
    await s.getByRole('combobox', { name: 'Spend period' }).selectOptions('7')
    await expect
      .poll(() => paths)
      .toContain('/api/accounts/c7k2mq/spend?range=7')
  })
  it('separates pending, unavailable and zero spend and opens only the account invoice route', async () => {
    const accountId = 'c7k2mq'
    const now = Date.UTC(2026, 11, 1)
    vi.stubGlobal('fetch', async (url: string) => {
      if (url.endsWith('/billing/statement'))
        return Response.json({
          state: 'observed',
          profile: {
            name: 'Acme',
            email: 'owner@example.test',
            country: 'AU',
            card: { brand: 'Visa', last4: '4242' },
            canUpdate: true,
          },
          accountId,
          currency: 'AUD',
          prepaidAudMinor: 9900,
          latestInvoicesPaidMinor: 8500,
          latestInvoicesCreditAppliedMinor: 500,
          periods: [{ orderId: 'order-a', paidThrough: now, paidMinor: 8500 }],
          invoices: [
            {
              id: 'in_1',
              reference: 'INV-1',
              status: 'paid',
              issuedAt: now,
              currency: 'AUD',
              totalMinor: 9000,
              paidMinor: 8500,
              hosted: true,
            },
          ],
          nextCursor: null,
        })
      if (url.includes('/billing/usage?'))
        return Response.json({
          version: 1,
          accountId,
          currency: 'AUD',
          timeZone: 'UTC',
          through: now,
          nextCursor: null,
          days: [
            {
              date: '2026-11-30',
              computersMinor: 500,
              tokensMinor: null,
              backupsMinor: 0,
              pending: true,
            },
          ],
        })
      return Response.json({}, { status: 404 })
    })
    const s = await renderRoute('/usage', {
      claws: [],
      me: {
        email: 'owner@example.test',
        accounts: [{ id: accountId, role: 'owner', name: 'Acme' }],
      },
    })

    await expect
      .element(s.getByRole('definition').filter({ hasText: 'Unavailable' }))
      .toBeVisible()
    await expect
      .element(s.getByRole('definition').filter({ hasText: '$0.00' }))
      .toBeVisible()
    await expect.element(s.getByText(/Includes pending charges/)).toBeVisible()
    await s.getByRole('combobox', { name: 'Interval' }).selectOptions('Week')
    await expect.element(s.getByText('Spend per week')).toBeVisible()
    const billing = await renderRoute('/billing', {
      claws: [],
      me: {
        email: 'owner@example.test',
        accounts: [
          { id: accountId, role: 'owner', name: 'Acme' },
          { id: 'c9zzzz', role: 'owner', name: 'Beta' },
        ],
      },
    })
    await expect
      .element(billing.getByRole('link', { name: 'View invoice INV-1' }))
      .toHaveAttribute('href', '/api/accounts/c7k2mq/billing/statement/in_1')
    await expect
      .element(billing.getByRole('button', { name: 'Update payment method' }))
      .toBeVisible()
    await expect.element(billing.getByText('Visa •••• 4242')).toBeVisible()
    const prefix = import.meta.env.VITE_BILLING_CAPTURE_PREFIX
    if (prefix) await import('@/styles/index.css')
    if (prefix)
      for (const width of [390, 1280]) {
        await page.viewport(width, 1650)
        await document.fonts.ready
        await page.screenshot({ path: prefix + width + '.png' })
      }
  })
})
