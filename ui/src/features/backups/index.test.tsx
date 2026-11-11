import { renderRoute } from '@/test/render-route'
import { describe, expect, it } from 'vitest'
import type { ClawBackups } from '@/lib/console-api'

const now = Date.now()
const backups: ClawBackups[] = [
  {
    claw: 'acme',
    label: 'Acme assistant',
    state: 'on',
    included: true,
    every: '6 hours',
    keeps: '7 daily, 4 weekly, 12 monthly',
    points: [0, 1, 2].map((i) => ({
      id: `p${i}`,
      at: new Date(now - (2 + 6 * i) * 3600_000).toISOString(),
      kind: 'scheduled' as const,
    })),
  },
  {
    claw: 'ops',
    label: 'Acme ops',
    state: 'off',
    included: false,
    every: '6 hours',
    keeps: '7 daily, 4 weekly, 12 monthly',
    points: [],
  },
]

describe('Backups page', () => {
  it('shows each claw, the newest backup first, and asks for no key', async () => {
    const s = await renderRoute('/backups', { backups })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    await expect.element(s.getByText('2 h ago')).toBeVisible()
    await expect.element(s.getByText('Older backups (2)')).toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Add backups to my plan' }))
      .toBeVisible()
    expect(document.body.textContent).not.toMatch(/passphrase|secret/i)
  })

  it('restores only after the claw name is typed', async () => {
    const s = await renderRoute('/backups', { backups })
    await s
      .getByRole('button', { name: /^Restore / })
      .first()
      .click()
    await expect
      .element(s.getByText(/a new backup of the claw as it is now/))
      .toBeVisible()
    const go = s.getByRole('button', { name: 'Restore', exact: true })
    await expect.element(go).toBeDisabled()
    await s.getByLabelText('Type Acme assistant to confirm').fill('Acme')
    await expect.element(go).toBeDisabled()
    await s
      .getByLabelText('Type Acme assistant to confirm')
      .fill('Acme assistant')
    await expect.element(go).toBeEnabled()
    // Production has no restore route yet: it says so instead of pretending.
    await go.click()
    await expect
      .element(s.getByText(/Backups are not connected yet/))
      .toBeVisible()
  })
})
