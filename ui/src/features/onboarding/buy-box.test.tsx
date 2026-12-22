import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'

const me = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
  accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'owner' }],
}

afterEach(() => {
  sessionStorage.removeItem('purchase-intent')
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('Create an agent', () => {
  it.each([true, false])(
    'recovers a named checkout after a lost response with the plan on sale = %s',
    async (onSale) => {
      const request = '627b9681-2038-41f5-a9c4-7149cb02e752'
      sessionStorage.setItem(
        'purchase-intent',
        JSON.stringify({
          selection: JSON.stringify(['c7k2mq', 'personal', null, 'Barnacle']),
          request,
        })
      )
      const send = vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes('/session'))
          return Response.json({ state: 'complete' })
        if (init?.method === 'POST')
          return Response.json({
            order_id: '0b0e7d3c-1111-4222-8333-444455556666',
          })
        return Response.json({
          products: [
            { sku: 'personal', label: 'Personal', on_sale: onSale },
            ...(!onSale ? [{ sku: 'team', label: 'Team' }] : []),
          ],
        })
      })
      vi.stubGlobal('fetch', send)
      const screen = await renderRoute('/accounts/c7k2mq/buy', { me })
      await expect
        .element(screen.getByLabelText('Agent name (optional)'))
        .toHaveValue('Barnacle')
      if (!onSale)
        await expect
          .element(screen.getByRole('button', { name: 'Continue to payment' }))
          .toBeDisabled()
      await screen
        .getByRole('button', {
          name: onSale ? 'Continue to payment' : 'Resume previous checkout',
        })
        .click()
      await expect
        .poll(
          () =>
            send.mock.calls.find(([, init]) => init?.method === 'POST')?.[1]
              ?.body
        )
        .toBe(
          JSON.stringify({
            sku: 'personal',
            agent_name: 'Barnacle',
            request_id: request,
          })
        )
    }
  )

  it('shows one compute estimate, credits and an amount preview without opening checkout', async () => {
    const calls: string[] = []
    vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
      calls.push((init?.method ?? 'GET') + ' ' + url)
      const base = {
        accountId: 'c7k2mq',
        currency: 'AUD',
        revision: '1',
        asOf: Date.now() - 1000,
        expiresAt: Date.now() + 60000,
      }
      if (url.endsWith('/funding'))
        return Response.json({
          ...base,
          state: 'verified',
          purchaseOptions: {
            presetsCents: [2000, 5000, 10000],
            minimumCents: 500,
            maximumCents: 100000,
            feeBps: 1500,
          },
          prepaidE8: 2000000000,
          heldE8: 200000000,
          settledNotPostedE8: 100000000,
          availableE8: 1700000000,
        })
      if (url.endsWith('/compute-estimate'))
        return Response.json({
          ...base,
          state: 'quoted',
          unit: 'hour',
          monthlyHours: 730,
          hourlyE8: 10000000,
          minimumHoldE8: 10000000,
          region: 'test',
          sku: 'compute',
          supplierPriceVersion: '1',
          fxVersion: '1',
        })
      return Response.json({}, { status: 404 })
    })
    const s = await renderRoute('/accounts/c7k2mq/buy', { me, claws: [] })
    const create = page.getByRole('button', { name: 'Create', exact: true })
    await expect.element(create).toBeDisabled()
    await page.getByLabelText('Display name').fill('Scout')
    await create.click()

    await expect.element(s.getByText('A$73.00')).toBeVisible()
    await expect.element(s.getByText('A$17.00')).toBeVisible()
    expect(s.getByText('Choose a plan').elements()).toHaveLength(0)
    await expect.element(s.getByText('Credits to add')).toBeVisible()
    expect(
      s
        .getByText(/Prepaid|On hold|Unposted|Preview only|Fund account/)
        .elements()
    ).toHaveLength(0)
    await s.getByRole('button', { name: 'A$20' }).click()
    await expect.element(s.getByText('A$23.00')).toBeVisible()
    await s.getByRole('button', { name: 'Custom' }).click()
    await s.getByLabelText(/Amount in AUD/).fill('4.99')
    await expect.element(s.getByRole('alert')).toBeVisible()
    await s.getByLabelText(/Amount in AUD/).fill('10')
    await expect.element(s.getByText('A$11.50')).toBeVisible()
    expect(
      calls.some(
        (c) =>
          c.startsWith('POST') || c.includes('/orders') || c.includes('/topups')
      )
    ).toBe(false)
  })
  it.each([
    ['verified', 'A$0.00'],
    ['pending', 'Pending'],
    ['expired', 'Unavailable'],
    ['inconsistent', 'Unavailable'],
    ['mismatched', 'Unavailable'],
  ])('distinguishes %s funding from missing data', async (state, result) => {
    vi.stubGlobal('fetch', async (url: string) =>
      url.endsWith('/funding')
        ? Response.json({
            accountId: state === 'mismatched' ? 'c235hc' : 'c7k2mq',
            currency: 'AUD',
            revision: '1',
            asOf: Date.now() - 2000,
            expiresAt: Date.now() + (state === 'expired' ? -1 : 60000),
            state: state === 'pending' ? 'pending' : 'verified',
            prepaidE8: 0,
            heldE8: 0,
            settledNotPostedE8: 0,
            availableE8: state === 'inconsistent' ? 200 : 0,
          })
        : Response.json({}, { status: 404 })
    )
    const s = await renderRoute('/create-agent', { me, claws: [] })
    const create = page.getByRole('button', { name: 'Create', exact: true })
    await expect.element(create).toBeDisabled()
    await page.getByLabelText('Display name').fill('Scout')
    await create.click()

    await expect
      .poll(() => s.getByText(result, { exact: true }).elements().length)
      .toBe(result === 'Unavailable' ? 2 : 1)
    await expect
      .element(s.getByRole('button', { name: 'Create agent', exact: true }))
      .toBeDisabled()
  })
  it.each([403, 404, 503])(
    'does not infer funds or a quote on %s',
    async (status) => {
      vi.stubGlobal('fetch', async () => Response.json({}, { status }))
      const s = await renderRoute('/create-agent', { me, claws: [] })
      const create = page.getByRole('button', { name: 'Create', exact: true })
      await expect.element(create).toBeDisabled()
      await page.getByLabelText('Display name').fill('Scout')
      await create.click()

      await expect.element(s.getByText('Estimated monthly cost')).toBeVisible()
      await expect
        .poll(
          () => s.getByText('Unavailable', { exact: true }).elements().length
        )
        .toBe(status === 403 ? 1 : 2)
      expect(s.getByText('A$0.00').elements()).toHaveLength(0)
    }
  )
})
