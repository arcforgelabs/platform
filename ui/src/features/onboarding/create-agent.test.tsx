import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'

const account = (id: string, name: string) => ({ id, name, role: 'owner' })
const me = (accounts: unknown[]) => ({
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
  accounts,
})

afterEach(() => vi.unstubAllGlobals())

describe('Create an agent page', () => {
  it('shows no account picker for a person with one account', async () => {
    vi.stubGlobal('fetch', async (url: string) =>
      Response.json(url.endsWith('/local-gateways') ? [] : { products: [] })
    )
    const s = await renderRoute('/create-agent', {
      me: me([account('c7k2mq', 'Acme')]),
    })
    await expect
      .element(s.getByRole('heading', { name: 'Create an agent' }))
      .toBeVisible()
    expect(
      s.getByRole('combobox', { name: 'Account' }).elements()
    ).toHaveLength(0)
    await expect
      .element(s.getByRole('button', { name: 'Cloud', exact: true }))
      .toHaveAttribute('aria-pressed', 'true')
    const local = s.getByRole('button', { name: 'Local', exact: true })
    await local.click()
    await expect.element(local).toHaveAttribute('aria-pressed', 'true')
    await expect
      .element(s.getByRole('button', { name: 'Get a pairing code' }))
      .toBeVisible()
  })

  it('lets a person with two accounts pick one by its name', async () => {
    vi.stubGlobal('fetch', async () => Response.json({ products: [] }))
    const s = await renderRoute('/create-agent', {
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Arc Forge')]),
    })
    const picker = s.getByRole('combobox', { name: 'Account' })
    await expect.element(picker).toHaveTextContent('AcmeArc Forge')
  })

  it('keeps the intended account when opening an old purchase link', async () => {
    vi.stubGlobal('fetch', async () => Response.json({ products: [] }))
    const s = await renderRoute('/accounts/c235hc/buy', {
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Arc Forge')]),
    })
    await expect
      .element(s.getByRole('combobox', { name: 'Account' }))
      .toHaveValue('c235hc')
    expect(s.router.state.location.pathname).toBe('/create-agent')
  })

  it('never substitutes a different account for an inaccessible one', async () => {
    const s = await renderRoute('/accounts/c235hc/buy', {
      me: me([account('c7k2mq', 'Acme')]),
    })
    await expect
      .element(s.getByText('Only an account owner can create an agent.'))
      .toBeVisible()
    expect(s.getByRole('radio').elements()).toHaveLength(0)
  })
})
