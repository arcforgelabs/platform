import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'

const account = (id: string, name: string) => ({ id, name, role: 'owner' })
const me = (accounts: unknown[]) => ({
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
  accounts,
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Create an agent page', () => {
  it('shows no account picker for a person with one account', async () => {
    vi.stubGlobal('fetch', async (url: string) =>
      Response.json(url.endsWith('/local-gateways') ? [] : { products: [] })
    )
    const s = await renderRoute('/create-agent', {
      claws: [],
      me: me([account('c7k2mq', 'Acme')]),
    })
    await s.getByLabelText('Agent name (optional)').fill('Scout')

    await expect
      .element(s.getByRole('heading', { name: 'Create an agent' }))
      .toBeVisible()
    expect(
      s.getByRole('combobox', { name: 'Account' }).elements()
    ).toHaveLength(0)
    expect(
      s.getByRole('group', { name: 'Gateway hosting' }).elements()
    ).toHaveLength(0)
    const local = s.getByRole('button', { name: 'Local', exact: true })
    await local.click()
    await expect
      .element(s.getByLabelText('Agent name (optional)'))
      .not.toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Get a pairing code' }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Cloud', exact: true }).click()
    await expect
      .element(s.getByLabelText('Agent name (optional)'))
      .toHaveValue('Scout')
  })

  it('uses only the sidebar for multiple accounts', async () => {
    vi.stubGlobal('fetch', async () => Response.json({ products: [] }))
    const s = await renderRoute('/create-agent', {
      claws: [],
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Arc Forge')]),
    })
    await s.getByLabelText('Agent name (optional)').fill('Scout')

    expect(
      s.getByRole('combobox', { name: 'Account' }).elements()
    ).toHaveLength(0)
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await expect
      .element(s.getByRole('button', { name: 'Acme', exact: true }))
      .toBeVisible()
  })

  it('keeps the intended account when opening an old purchase link', async () => {
    vi.stubGlobal('fetch', async () => Response.json({ products: [] }))
    const s = await renderRoute('/accounts/c235hc/buy', {
      claws: [],
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Arc Forge')]),
    })
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await expect
      .element(s.getByRole('button', { name: 'Arc Forge', exact: true }))
      .toBeVisible()
    expect(s.router.state.location.pathname).toBe('/create-agent')
  })

  it('keeps a sidebar selection on the way from Agents to New agent', async () => {
    vi.stubGlobal('fetch', async (url: string) =>
      Response.json(url.endsWith('/orders') ? { products: [] } : [])
    )
    const s = await renderRoute('/agents', {
      claws: [],
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Studio')]),
    })
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await s.getByRole('button', { name: 'Acme', exact: true }).click()
    await page.getByRole('menuitem', { name: 'Studio' }).click()
    await s.getByRole('link', { name: 'Create agent' }).click()
    await s.getByLabelText('Agent name (optional)').fill('Test')
    expect(
      page.getByRole('dialog', { name: 'New agent' }).elements()
    ).toHaveLength(0)
    await expect
      .element(s.getByLabelText('Agent name (optional)'))
      .toHaveValue('Test')
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await expect
      .element(s.getByRole('button', { name: 'Studio', exact: true }))
      .toBeVisible()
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
