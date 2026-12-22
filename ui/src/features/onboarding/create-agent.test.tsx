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

afterEach(() => vi.unstubAllGlobals())

describe('Create an agent page', () => {
  it('keeps the draft through template browsing and funding review, and clears it on account switch', async () => {
    const entry = {
      id: '@openclaw/web-evidence-researcher',
      name: 'Web evidence researcher',
      version: '0.1.5',
      categories: ['research'],
      publisher: 'OpenClaw',
      summary: 'Check sources',
    }
    vi.stubGlobal('fetch', async (url: string) =>
      url.includes('clawhub-templates')
        ? Response.json(
            url.includes('?')
              ? { template: { ...entry, usable: true } }
              : { templates: [entry] }
          )
        : Response.json({}, { status: 404 })
    )
    const s = await renderRoute('/create-agent', {
      claws: [],
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Studio')]),
    })
    const modal = page.getByRole('dialog')
    const button = (name: string) =>
      modal.getByRole('button', { name, exact: true })
    await modal.getByLabelText('Display name').fill('Nova')
    await button('blue').click()
    await expect.element(button('blue')).toHaveAttribute('aria-pressed', 'true')
    await button('Browse templates').click()
    await s
      .getByRole('searchbox', { name: 'Search templates' })
      .fill('research')
    await s.getByText('Web evidence researcher').click()
    await expect
      .element(s.getByRole('button', { name: 'Use template' }))
      .toBeEnabled()
    await s.getByRole('button', { name: 'Use template' }).click()
    await button('Create').click()
    await expect.element(s.getByRole('heading', { name: 'Nova' })).toBeVisible()
    await s.getByRole('button', { name: 'Edit identity' }).click()
    await expect
      .element(modal.getByLabelText('Display name'))
      .toHaveValue('Nova')
    await button('Cancel').click()
    await expect.element(s.getByRole('heading', { name: 'Nova' })).toBeVisible()
    expect(
      page.getByRole('combobox', { name: 'Account' }).elements()
    ).toHaveLength(0)
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await s.getByRole('button', { name: 'Acme', exact: true }).click()
    await page.getByRole('menuitem', { name: 'Studio' }).click()
    await expect.element(modal.getByLabelText('Display name')).toHaveValue('')
    await button('Cancel').click()
    await expect.poll(() => s.router.state.location.pathname).toBe('/agents')
  })

  it('shows no account picker for a person with one account', async () => {
    vi.stubGlobal('fetch', async (url: string) =>
      Response.json(url.endsWith('/local-gateways') ? [] : { products: [] })
    )
    const s = await renderRoute('/create-agent', {
      claws: [],
      me: me([account('c7k2mq', 'Acme')]),
    })
    const create = page.getByRole('button', { name: 'Create', exact: true })
    await expect.element(create).toBeDisabled()
    await page.getByLabelText('Display name').fill('Scout')
    await create.click()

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
    await expect.element(s.getByText('Cloud compute')).not.toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Get a pairing code' }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Cloud', exact: true }).click()
    await expect
      .element(s.getByRole('heading', { name: 'Scout' }))
      .toBeVisible()
  })

  it('uses only the sidebar for multiple accounts', async () => {
    vi.stubGlobal('fetch', async () => Response.json({ products: [] }))
    const s = await renderRoute('/create-agent', {
      claws: [],
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Arc Forge')]),
    })
    const create = page.getByRole('button', { name: 'Create', exact: true })
    await expect.element(create).toBeDisabled()
    await page.getByLabelText('Display name').fill('Scout')
    await create.click()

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
    await page.getByLabelText('Display name').fill('Scout')
    await page.getByRole('button', { name: 'Create', exact: true }).click()
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await expect
      .element(s.getByRole('button', { name: 'Arc Forge', exact: true }))
      .toBeVisible()
    expect(s.router.state.location.pathname).toBe('/create-agent')
  })

  it('keeps a sidebar selection on the way from Agents to New agent', async () => {
    vi.stubGlobal('fetch', async () => Response.json([]))
    const s = await renderRoute('/agents', {
      claws: [],
      me: me([account('c7k2mq', 'Acme'), account('c235hc', 'Studio')]),
    })
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await s.getByRole('button', { name: 'Acme', exact: true }).click()
    await page.getByRole('menuitem', { name: 'Studio' }).click()
    await s.getByRole('link', { name: 'Create agent' }).click()
    await page.getByLabelText('Display name').fill('Test')
    expect(
      page.getByRole('dialog').getByRole('combobox').elements()
    ).toHaveLength(0)
    await page.getByRole('button', { name: 'Create', exact: true }).click()
    await expect.element(s.getByText('Studio', { exact: true })).toBeVisible()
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
