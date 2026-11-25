import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { demoBilling } from '@/lib/demo-data'

describe('Billing page', () => {
  it('shows the plan, the details with Update and the invoice history', async () => {
    const s = await renderRoute('/billing', { billing: demoBilling })
    await expect.element(s.getByText('Business', { exact: true })).toBeVisible()
    await expect.element(s.getByText('Visa ••••4242')).toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Open billing portal' }))
      .toBeVisible()
    await expect.element(s.getByText('1 Oct 2026')).toBeVisible()
  })
})

describe('Billing page before billing is connected', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('keeps the whole layout, with dashes and an empty invoice area', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json({ error: 'not found' }, { status: 404 }))
    )
    const s = await renderRoute('/billing', {})
    await expect
      .element(s.getByText('Invoice history', { exact: true }))
      .toBeVisible()
    await expect.element(s.getByText('No invoice history yet')).toBeVisible()
    await expect.element(s.getByText('Payment method')).toBeVisible()
    await expect.element(s.getByText('Plan', { exact: true })).toBeVisible()
    expect(s.getByText('is not connected yet').elements()).toHaveLength(0)
  })
})
