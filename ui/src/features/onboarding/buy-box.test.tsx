import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'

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
        .element(screen.getByRole('figure', { name: 'Agent preview' }))
        .toHaveTextContent('Barnacle')
      if (!onSale)
        await expect
          .element(screen.getByRole('button', { name: 'Pay with Stripe' }))
          .toBeDisabled()
      await screen
        .getByRole('button', {
          name: onSale ? 'Pay with Stripe' : 'Resume checkout',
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

  it.each([
    ['blank', ''],
    ['typed', 'Clawdia'],
    ['after correcting an invalid name', 'Clawdia'],
  ])('opens a durable order with a name %s', async (method, name) => {
    vi.spyOn(Math, 'random').mockReturnValue(0)
    const chosenName = name || 'Rock Lobster'
    const sent: unknown[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes('/session'))
          return Response.json({ state: 'complete' })
        if (url.endsWith('0b0e7d3c-1111-4222-8333-444455556666'))
          return Response.json({
            status: 'confirmed',
            setup: 'in_progress',
            agent_name: chosenName,
          })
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
    const progress = s.getByRole('navigation', {
      name: 'Agent setup progress',
    })
    const preview = s.getByRole('figure', { name: 'Agent preview' })
    const agent = preview.getByRole('textbox', { name: 'Agent name' })
    const next = preview.getByRole('button', { name: 'See plans' })
    await expect.element(agent).toBeVisible()
    if (method === 'after correcting an invalid name') {
      await agent.fill('Arc!')
      await next.click()
      await expect.element(preview.getByRole('alert')).toBeVisible()
      expect(sent).toEqual([])
    }
    if (name) await agent.fill(name)
    await expect
      .element(progress.getByRole('listitem').filter({ hasText: /^Name$/ }))
      .toHaveAttribute('aria-current', 'step')
    await next.click()
    expect(sent).toEqual([])
    await expect
      .element(progress.getByRole('listitem').filter({ hasText: /^Plan$/ }))
      .toHaveAttribute('aria-current', 'step')
    await expect.element(preview).toHaveTextContent(chosenName)
    await expect
      .element(preview)
      .not.toHaveTextContent('No address or version yet')
    await expect.element(preview).toHaveTextContent('No backup yet')
    await expect
      .element(preview.getByRole('button', { name: `Open ${chosenName}` }))
      .toBeDisabled()
    await expect
      .element(preview.getByRole('button', { name: `More for ${chosenName}` }))
      .toBeDisabled()
    // The offer and the spend before payment, in few words (Samuel, 17 Nov
    // 2026): price, points, then the GST total and the AI limit in small
    // print. AI use is never a cost (a share used, Samuel 16 Nov 2026).
    const plan = s.getByRole('radio', { name: 'Personal' })
    await expect.element(plan).toBeChecked()
    await expect
      .element(plan)
      .toHaveAccessibleDescription(
        'A$865/mo + GST Your own managed AI agent AI use included Cancel any time A$951.50/mo with GST. AI stops at your monthly limit.'
      )
    await expect
      .element(s.getByRole('link', { name: 'Terms' }))
      .toHaveAttribute('href', 'https://arcforge.au/terms')
    // A plan whose buy button would be refused is not listed.
    expect(s.getByRole('radio').elements()).toHaveLength(1)
    await s.getByRole('button', { name: 'Pay with Stripe' }).click()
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
          agent_name: chosenName,
          request_id: expect.any(String),
        },
      },
    ])
    await expect
      .element(s.getByRole('status'))
      .toHaveTextContent('We’re setting up your agent.')
    await expect
      .element(progress.getByRole('listitem').filter({ hasText: /^Pay$/ }))
      .toHaveAttribute('aria-current', 'step')
    await expect.element(preview).toHaveTextContent(chosenName)
    await expect.element(preview).toHaveTextContent('Setting up')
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
      .toHaveTextContent('Only the account owner can buy a plan.')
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
      .element(s.getByText('You can’t buy a plan here yet.'))
      .toBeVisible()
  })
})
