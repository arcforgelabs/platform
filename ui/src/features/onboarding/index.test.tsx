import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'

const base = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
}

afterEach(() => vi.unstubAllGlobals())

describe('Name your account (first visit after sign-up)', () => {
  it('asks a person with no account to name one, and sends the name', async () => {
    const calls: { url: string; body: unknown }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({ url, body: JSON.parse(String(init?.body ?? 'null')) })
        return Response.json(
          { id: 'c7k2mq', name: 'Acme', role: 'owner' },
          { status: 201 }
        )
      })
    )
    const s = await renderRoute('/', { me: { ...base, accounts: [] } })
    await expect
      .element(s.getByRole('heading', { name: 'Name your account' }))
      .toBeVisible()
    const create = s.getByRole('button', { name: 'Create account' })
    await expect.element(create).toBeDisabled()
    await s.getByLabelText('Account name').fill('Acme')
    await create.click()
    await vi.waitFor(() =>
      expect(calls).toContainEqual({
        url: '/api/accounts',
        body: { name: 'Acme' },
      })
    )
  })

  it('asks the person to open the email link when Keycloak waits for it', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url === '/api/me'
          ? Response.json({ ...base, accounts: [] })
          : Response.json(
              { id: 'c7k2mq', name: 'Acme', role: 'owner', pending: true },
              { status: 202 }
            )
      )
    )
    const s = await renderRoute('/', { me: { ...base, accounts: [] } })
    await s.getByLabelText('Account name').fill('Acme')
    await s.getByRole('button', { name: 'Create account' }).click()
    await expect
      .element(s.getByRole('status'))
      .toHaveTextContent('Open the link we sent to your email to finish.')
  })

  it('goes on to Buy a box once the account is made', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url === '/api/accounts'
          ? Response.json(
              { id: 'c7k2mq', name: 'Acme', role: 'owner' },
              { status: 201 }
            )
          : Response.json({
              products: [{ sku: 'personal', label: 'Personal' }],
            })
      )
    )
    const s = await renderRoute('/', { me: { ...base, accounts: [] } })
    await s.getByLabelText('Account name').fill('Acme')
    await s.getByRole('button', { name: 'Create account' }).click()
    await vi.waitFor(() =>
      expect(s.router.state.location.pathname).toBe('/accounts/c7k2mq/buy')
    )
  })

  it("shows the Worker's reason when it refuses", async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(
          { error: 'You have an account with no box. Use it first' },
          { status: 409 }
        )
      )
    )
    const s = await renderRoute('/', { me: { ...base, accounts: [] } })
    await s.getByLabelText('Account name').fill('Second')
    await s.getByRole('button', { name: 'Create account' }).click()
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('You have an account with no box. Use it first')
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
      .element(s.getByRole('heading', { name: 'Name your account' }))
      .not.toBeInTheDocument()
  })

  it('does not show while the Worker does not list accounts yet', async () => {
    const s = await renderRoute('/', { me: base, claws: [] })
    await expect
      .element(s.getByRole('heading', { name: /^Agents/ }))
      .toBeVisible()
  })
})
