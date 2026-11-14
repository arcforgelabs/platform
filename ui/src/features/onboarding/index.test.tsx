import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'

const base = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
}
const products = { products: [{ sku: 'personal', label: 'Personal' }] }

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// An account is made on purchase of a box, never on its own.
describe('First box (a person with no account)', () => {
  it('asks for a plan, an agent name and an account name, then opens the same-origin durable order', async () => {
    const sent: unknown[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes('/session'))
          return Response.json({ state: 'complete' })
        if (init?.method !== 'POST') return Response.json(products)
        sent.push({ url, body: JSON.parse(String(init?.body)) })
        return Response.json(
          { order_id: '0b0e7d3c-1111-4222-8333-444455556666' },
          { status: 201 }
        )
      })
    )
    const s = await renderRoute('/', { me: { ...base, accounts: [] } })
    await expect
      .element(s.getByRole('heading', { name: 'Create an agent' }))
      .toBeVisible()
    await expect
      .element(s.getByRole('heading', { name: 'Name your account' }))
      .not.toBeInTheDocument()
    const pay = s.getByRole('button', { name: 'Continue to payment' })
    await s.getByRole('radio', { name: 'Personal' }).click()
    await s.getByLabelText('Agent name').fill('Helper')
    await expect.element(pay).toBeDisabled()
    await s.getByLabelText('Account name').fill('Acme')
    await pay.click()
    await vi.waitFor(() =>
      expect(s.router.state.location.pathname).toBe(
        '/purchase/0b0e7d3c-1111-4222-8333-444455556666'
      )
    )
    expect(sent).toEqual([
      {
        url: '/api/orders',
        body: {
          sku: 'personal',
          agent_name: 'Helper',
          account_name: 'Acme',
          request_id: expect.any(String),
        },
      },
    ])
  })

  it('after payment, asks the person to open the email link', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json({ status: 'paid', account_id: 'c7k2mq' }))
    )
    const s = await renderRoute('/?order=o-1', {
      me: { ...base, accounts: [] },
    })
    await expect
      .element(s.getByRole('status'))
      .toHaveTextContent(
        'Payment received. Open the link we sent to your email to finish your account.'
      )
  })

  it('waits while the payment is not in yet', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json({ status: 'pending', account_id: null }))
    )
    const s = await renderRoute('/?order=o-1', {
      me: { ...base, accounts: [] },
    })
    await expect
      .element(s.getByRole('status'))
      .toHaveTextContent('Waiting for the payment to finish.')
  })

  it("shows the Worker's reason when it refuses", async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (_url: string, init?: RequestInit) =>
        init?.method !== 'POST'
          ? Response.json(products)
          : Response.json(
              { error: 'You own 5 accounts, the most allowed' },
              { status: 409 }
            )
      )
    )
    const s = await renderRoute('/', { me: { ...base, accounts: [] } })
    await s.getByRole('radio', { name: 'Personal' }).click()
    await s.getByLabelText('Agent name').fill('Helper')
    await s.getByLabelText('Account name').fill('Acme')
    await s.getByRole('button', { name: 'Continue to payment' }).click()
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('You own 5 accounts, the most allowed')
  })

  it('does not show for a person who has an account', async () => {
    const s = await renderRoute('/', {
      me: {
        ...base,
        accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'member' }],
      },
      claws: [],
    })
    await expect
      .element(s.getByRole('heading', { name: /^Agents/ }))
      .toBeVisible()
    await expect
      .element(s.getByRole('heading', { name: 'Create an agent' }))
      .not.toBeInTheDocument()
  })

  it('does not show while the Worker does not list accounts yet', async () => {
    const s = await renderRoute('/', { me: base, claws: [] })
    await expect
      .element(s.getByRole('heading', { name: /^Agents/ }))
      .toBeVisible()
  })
})

it('keeps an old authenticated order return reachable after accounts appear without claiming an unpaid existing order was paid', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      Response.json({
        status: 'pending',
        account_id: 'c7k2mq',
        purchase_account: 'c7k2mq',
      })
    )
  )
  const s = await renderRoute('/?order=0b0e7d3c-1111-4222-8333-444455556666', {
    me: {
      ...base,
      accounts: [{ id: 'c7k2mq', name: 'Example', role: 'owner' }],
    },
  })
  await expect
    .element(s.getByRole('status'))
    .toHaveTextContent('Waiting for the payment to finish.')
  await expect
    .element(s.getByRole('link', { name: 'Continue this order' }))
    .toHaveAttribute(
      'href',
      '/purchase/0b0e7d3c-1111-4222-8333-444455556666?account=c7k2mq'
    )
})
