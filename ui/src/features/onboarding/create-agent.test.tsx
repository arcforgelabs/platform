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
    vi.stubGlobal('fetch', async () => Response.json({ products: [] }))
    const s = await renderRoute('/create-agent', {
      me: me([account('c7k2mq', 'Acme')]),
    })
    await expect
      .element(s.getByRole('heading', { name: 'Name your agent' }))
      .toBeVisible()
    expect(
      s.getByRole('combobox', { name: 'Account' }).elements()
    ).toHaveLength(0)
    await s.getByRole('button', { name: 'Local setup' }).click()
    await expect
      .element(s.getByRole('heading', { name: 'Local setup' }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Cloud setup' }).click()
    await expect
      .element(s.getByRole('heading', { name: 'Name your agent' }))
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
})
