import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { demoBilling } from '@/lib/demo-data'

afterEach(() => vi.unstubAllGlobals())

describe('Add an organisation', () => {
  it('makes an empty organisation, then offers its first agent or Skip', async () => {
    const sent: unknown[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (path: string, init?: RequestInit) => {
        if (path === '/api/accounts' && init?.method === 'POST') {
          sent.push(JSON.parse(String(init.body)))
          return Response.json(
            { id: 'cnew00', name: 'Acme Labs', pending: true },
            { status: 201 }
          )
        }
        return Response.json({}, { status: 404 })
      })
    )
    const s = await renderRoute('/billing', { billing: demoBilling })
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await s.getByRole('button', { name: 'jordan' }).click()
    await s.getByRole('menuitem', { name: 'Add an organisation' }).click()
    await s.getByLabelText('Name').fill('Acme Labs')
    await s.getByRole('button', { name: 'Add organisation' }).click()
    await expect.element(s.getByText('Acme Labs is ready')).toBeVisible()
    expect(sent).toEqual([{ name: 'Acme Labs' }])
    await expect
      .element(s.getByRole('link', { name: 'Create first agent' }))
      .toHaveAttribute('href', '/create-agent')
    await s.getByRole('button', { name: 'Skip' }).click()
    await expect
      .element(s.getByText('Acme Labs is ready'))
      .not.toBeInTheDocument()
  })

  it('shows the Worker refusal', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(
          { error: 'You own 5 accounts, the most allowed' },
          { status: 409 }
        )
      )
    )
    const s = await renderRoute('/billing', { billing: demoBilling })
    await s.getByRole('button', { name: 'Open navigation' }).click()
    await s.getByRole('button', { name: 'jordan' }).click()
    await s.getByRole('menuitem', { name: 'Add an organisation' }).click()
    await s.getByLabelText('Name').fill('Acme Labs')
    await s.getByRole('button', { name: 'Add organisation' }).click()
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('You own 5 accounts, the most allowed')
  })
})
