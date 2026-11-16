import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'

const me = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
  accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'owner' }],
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('Create an agent', () => {
  it('sends the plan and agent name for this account, then opens the same-origin durable order', async () => {
    const sent: unknown[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes('/session'))
          return Response.json({ state: 'complete' })
        if (init?.method !== 'POST')
          return Response.json({
            products: [
              {
                sku: 'personal',
                label: 'Personal',
                summary: 'Your own managed AI agent.',
                price_aud_month: 865,
                gst_percent: 10,
                ai_allowance: true,
                cancel_anytime: true,
                on_sale: true,
              },
              {
                sku: 'team-server',
                label: 'Team server',
                cancel_anytime: true,
                on_sale: false,
              },
            ],
          })
        sent.push({ url, body: JSON.parse(String(init?.body)) })
        return Response.json(
          { order_id: '0b0e7d3c-1111-4222-8333-444455556666' },
          { status: 201 }
        )
      })
    )
    const s = await renderRoute('/accounts/c7k2mq/buy', { me })
    const pay = s.getByRole('button', { name: 'Continue to payment' })
    await expect.element(pay).toBeDisabled()
    // The offer and the spend before payment: price, GST total, the AI
    // allowance (never its cost: a share used, Samuel 16 Nov 2026),
    // monthly billing and the way out.
    await expect
      .element(s.getByRole('radio', { name: 'Personal' }))
      .toHaveAccessibleDescription(
        /^Your own managed AI agent\.\s*A\$865 a month \+ GST \(A\$951\.50 a month in total\)\s*Includes a monthly AI allowance\. AI use stops when it is used up\. The console shows how much you used, as a percentage\.$/
      )
    await expect
      .element(s.getByText(/Billed each month until you cancel/))
      .toHaveTextContent(
        'You can cancel any time in Billing. The plan stops at the end of the paid month.'
      )
    // A plan whose buy button would be refused shows, but cannot be picked.
    const off = s.getByRole('radio', { name: 'Team server' })
    await expect.element(off).toBeDisabled()
    await expect.element(off).toHaveAccessibleDescription('Not on sale yet.')
    await s.getByRole('radio', { name: 'Personal' }).click()
    await s.getByLabelText('Agent name').fill('Acme helper')
    await pay.click()
    await vi.waitFor(() =>
      expect(s.router.state.location.pathname).toBe(
        '/purchase/0b0e7d3c-1111-4222-8333-444455556666'
      )
    )
    expect(sent).toEqual([
      {
        url: '/api/accounts/c7k2mq/orders',
        body: {
          sku: 'personal',
          agent_name: 'Acme helper',
          request_id: expect.any(String),
        },
      },
    ])
  })

  it('tells a member that only the owner buys', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(
          { error: 'Only the account owner can buy a box' },
          { status: 403 }
        )
      )
    )
    const s = await renderRoute('/accounts/c7k2mq/buy', { me })
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('Only the account owner can buy a box.')
  })

  it('says buying is not connected while the Worker route is missing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json({ error: 'not connected' }, { status: 404 })
      )
    )
    const s = await renderRoute('/accounts/c7k2mq/buy', { me })
    await expect
      .element(s.getByText('Buying is not connected yet.'))
      .toBeVisible()
  })
})
