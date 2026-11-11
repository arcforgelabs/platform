import { renderRoute } from '@/test/render-route'
import { describe, expect, it } from 'vitest'
import type { ClawBackups } from '@/lib/console-api'

const now = Date.now()
const backups: ClawBackups[] = [
  {
    claw: 'acme',
    label: 'Acme assistant',
    state: 'on',
    every: '6 h',
    keeps: '30 days',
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
    every: '6 h',
    keeps: '30 days',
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
      .element(s.getByText('Deleted with the claw if the plan ends.').first())
      .toBeVisible()
    expect(document.body.textContent).not.toMatch(/passphrase|secret/i)
  })

  it('turns backups back on with one button, no plan check', async () => {
    const s = await renderRoute('/backups', { backups })
    await expect.element(s.getByText('Turned off')).toBeVisible()
    await s.getByRole('button', { name: 'Turn on backups' }).click()
    await expect
      .element(s.getByText(/Backups are not connected yet/))
      .toBeVisible()
  })

  it('asks before it deletes all backups', async () => {
    const s = await renderRoute('/backups', { backups })
    await s.getByRole('button', { name: 'More for Acme assistant' }).click()
    await s.getByRole('menuitem', { name: 'Delete all backups' }).click()
    await expect
      .element(s.getByText('This cannot be undone. Backups turn off.'))
      .toBeVisible()
    await s.getByRole('button', { name: 'Delete', exact: true }).click()
    await expect
      .element(s.getByText(/Backups are not connected yet/))
      .toBeVisible()
  })

  it('restores only after the claw name is typed', async () => {
    const s = await renderRoute('/backups', { backups })
    await s
      .getByRole('button', { name: /^Restore / })
      .first()
      .click()
    await expect
      .element(s.getByText(/A backup of the claw as it is/))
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
