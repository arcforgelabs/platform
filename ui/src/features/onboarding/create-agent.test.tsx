import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'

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
      .element(s.getByRole('button', { name: 'Download setup' }))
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

  it('downloads account-bound setup and confirms the signed response', async () => {
    const pairing = 'd3f24df8-7697-48a0-870d-1c1fa8cac858'
    const proof = {
      version: 1,
      name: 'Test local agent',
      key: 'a'.repeat(43),
      signature: 'b'.repeat(86),
    }
    const endpoint = '/api/accounts/c7k2mq/local-gateways'
    const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
      if (url === '/arcforge-local-pair.mjs') {
        return new Response('#!/usr/bin/env node\n// test helper\n')
      }
      if (options?.method === 'POST') return Response.json({ pairing })
      if (options?.method === 'PUT') return Response.json({ id: 'local-agent' })
      return Response.json(
        url.endsWith('/local-gateways') ? [] : { products: [] }
      )
    })
    vi.stubGlobal('fetch', fetcher)
    const download = vi.spyOn(URL, 'createObjectURL')
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const s = await renderRoute('/create-agent', {
      me: me([account('c7k2mq', 'Acme')]),
    })
    await s.getByRole('button', { name: 'Local', exact: true }).click()
    await s.getByRole('textbox', { name: 'Local agent name' }).fill(proof.name)
    await s.getByRole('button', { name: 'Download setup' }).click()
    await expect
      .element(s.getByText(/Run setup on the Linux machine/))
      .toBeVisible()
    const script = await (download.mock.calls[0][0] as Blob).text()
    expect(script).toContain(JSON.stringify(['c7k2mq', pairing, proof.name]))
    expect(script).toContain('// test helper')
    expect(script).not.toContain('#!')
    const wrongFile = new File(
      ['{"gateway":{"token":"fixture-token"}}'],
      'openclaw.json',
      { type: 'application/json' }
    )
    await userEvent.upload(s.getByLabelText('Pairing response file'), wrongFile)
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('Choose the JSON response file created by this setup.')
    await expect
      .element(s.getByRole('button', { name: 'Confirm pairing' }))
      .toBeDisabled()
    expect(
      fetcher.mock.calls.some(([, options]) => options?.method === 'PUT')
    ).toBe(false)
    const file = new File(
      [JSON.stringify(proof)],
      'arcforge-local-response.json',
      { type: 'application/json' }
    )
    await userEvent.upload(s.getByLabelText('Pairing response file'), file)
    await s.getByRole('button', { name: 'Confirm pairing' }).click()
    await vi.waitFor(() => {
      expect(fetcher).toHaveBeenCalledWith(
        endpoint + '/' + pairing,
        expect.objectContaining({ method: 'PUT', body: JSON.stringify(proof) })
      )
    })
  })
})
