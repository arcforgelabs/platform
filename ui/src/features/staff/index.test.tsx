import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'

const staff = {
  email: 'samuel@arcforge.example',
  name: 'samuel',
  accountsUrl: null,
  staff: true,
}
const rows = [
  {
    order_id: '11111111-1111-4111-8111-111111111111',
    account_id: 'c7k2mq',
    sku: 'team',
    agent_name: 'Reef',
    owner_joined: 0,
    paid_at: 1,
    subscription_id: 'sub_1Abcdefghij',
    state: null,
    box_id: null,
  },
]

afterEach(() => vi.unstubAllGlobals())

describe('Staff page', () => {
  it('links a purchase for a new customer and shows the two Stripe values to set', async () => {
    const sent: unknown[] = []
    vi.stubGlobal('fetch', async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)))
      return Response.json(
        {
          order_id: '22222222-2222-4222-8222-222222222222',
          account_id: 'c9x8w7',
          stripe: {
            subscription: {
              id: 'sub_2Abcdefghij',
              metadata: { order_id: '22222222-2222-4222-8222-222222222222' },
            },
            price: { id: 'price_hand', metadata: { sku: 'team' } },
          },
        },
        { status: 201 }
      )
    })
    const s = await renderRoute('/staff', { me: staff, adoptions: rows })
    await expect
      .element(s.getByText('Waiting for the customer to join'))
      .toBeVisible()
    await userEvent.fill(
      s.getByRole('textbox', { name: 'Stripe subscription ID' }),
      'sub_2Abcdefghij'
    )
    await userEvent.fill(
      s.getByRole('textbox', { name: 'Customer email' }),
      'owner@acme.example'
    )
    await userEvent.fill(
      s.getByRole('textbox', { name: 'Account name' }),
      'Acme'
    )
    await userEvent.click(s.getByRole('button', { name: 'Link and build' }))
    await expect
      .element(s.getByText('order_id = 22222222-2222-4222-8222-222222222222'))
      .toBeVisible()
    await expect.element(s.getByText('sku = team')).toBeVisible()
    expect(sent).toEqual([
      {
        subscription_id: 'sub_2Abcdefghij',
        sku: 'team',
        agent_name: 'Reef',
        email: 'owner@acme.example',
        account_name: 'Acme',
      },
    ])
  })

  it('shows nothing to a person who is not staff', async () => {
    const s = await renderRoute('/staff', {
      me: { ...staff, staff: false },
      adoptions: [],
    })
    await expect
      .element(s.getByText('This page is for Arc Forge staff.'))
      .toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'Staff' }))
      .not.toBeInTheDocument()
  })
})
