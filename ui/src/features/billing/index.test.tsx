import { renderRoute } from '@/test/render-route'
import { describe, expect, it } from 'vitest'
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
