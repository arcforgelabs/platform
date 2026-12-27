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
  vi.restoreAllMocks()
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
    ).toHaveLength(1)
    const local = s.getByRole('button', { name: 'Local', exact: true })
    await local.click()
    await expect
      .element(s.getByText(/Separate Linux users alone/))
      .toHaveTextContent(/separate network, private storage and connector key/)
    await expect
      .element(s.getByLabelText('Agent name (optional)'))
      .not.toBeVisible()
    await expect
      .element(s.getByLabelText('Agent name', { exact: true }))
      .toHaveValue('Scout')
    await s.getByRole('radio', { name: 'Docker' }).click()
    await expect
      .element(s.getByText(/dedicated persistent volume/))
      .toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Download setup' }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Cloud', exact: true }).click()
    await expect
      .element(s.getByLabelText('Agent name (optional)'))
      .toHaveValue('Scout')
  })

  it('scopes the downloaded setup and confirmation to the chosen account and name', async () => {
    const id = 'd4dcd7ca-3b9a-469b-a280-791ab85e9c3b'
    const path = '/api/accounts/c7k2mq/local-gateways'
    const actualFetch = window.fetch.bind(window)
    const put = vi.fn()
    vi.stubGlobal('fetch', async (url: string, options?: RequestInit) => {
      if (url === '/arcforge-local-pair.mjs') return actualFetch(url)
      if (url === path && options?.method === 'POST')
        return Response.json({ pairing: id })
      if (options?.method === 'PUT') put(url, JSON.parse(String(options.body)))
      return Response.json(url.endsWith('/orders') ? { products: [] } : [])
    })
    let download = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement
    ) {
      download = this.href
    })
    const s = await renderRoute('/create-agent', {
      claws: [],
      me: me([account('c7k2mq', 'Acme')]),
    })
    await s.getByLabelText('Agent name (optional)').fill('Scout')
    await s.getByRole('button', { name: 'Local', exact: true }).click()
    await s.getByRole('button', { name: 'Download setup' }).click()
    const input = s.getByLabelText('Connect with confirmation file')
    await expect.element(input).toBeVisible()
    const script = await (await actualFetch(download)).text()
    expect(script).toContain(JSON.stringify(['c7k2mq', id, 'Scout', 'linux']))
    await input.upload(new File(['{}'], 'wrong.json'))
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('Choose the confirmation file for Scout.')
    expect(put).not.toHaveBeenCalled()
    const proof = {
      version: 1,
      name: 'Scout',
      key: 'a'.repeat(43),
      signature: 'b'.repeat(86),
    }
    await input.upload(
      new File(
        [JSON.stringify({ ...proof, extra: 'unrelated' })],
        'confirmation.json'
      )
    )
    await expect.poll(() => s.router.state.location.pathname).toBe('/agents')
    expect(put).toHaveBeenCalledWith(path + '/' + id, proof)
    expect(s.router.state.location.search).toMatchObject({ account: 'c7k2mq' })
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
