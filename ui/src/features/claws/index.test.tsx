import { renderRoute } from '@/test/render-route'
import { describe, expect, it } from 'vitest'
import type { Claw } from '@/lib/api'

const claws: Claw[] = [
  {
    name: 'acme',
    label: 'Acme assistant',
    url: 'https://acme.example.test/',
    status: 'online',
  },
]

describe('Claws page', () => {
  it('opens each claw at its own address in a new tab', async () => {
    const s = await renderRoute('/', { claws })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    const open = s.getByRole('link', { name: 'Open' })
    await expect.element(open).toHaveAttribute('href', claws[0].url)
    await expect.element(open).toHaveAttribute('target', '_blank')
  })

  it('offers Export on every claw', async () => {
    const s = await renderRoute('/', { claws })
    await s.getByRole('button', { name: 'Export Acme assistant' }).click()
    // Production has no export route yet: it says so instead of pretending.
    await expect
      .element(s.getByText(/Backups are not connected yet/))
      .toBeVisible()
  })

  it('tells a person with no claws who adds them', async () => {
    const s = await renderRoute('/', { claws: [] })
    await expect
      .element(s.getByText('No claws yet. Your Arc Forge contact adds you.'))
      .toBeVisible()
  })

  it('suggests two-step sign-in once, and Skip hides it', async () => {
    localStorage.removeItem('two-step-nudge')
    const me = {
      email: 'jordan@acme.example',
      name: 'jordan',
      accountsUrl: 'https://accounts.example.test/realms/arcforge/account',
    }
    const s = await renderRoute('/', { claws, me })
    await expect
      .element(s.getByRole('link', { name: 'Set up' }))
      .toHaveAttribute(
        'href',
        'https://accounts.example.test/realms/arcforge/account/account-security/signing-in'
      )
    await s.getByRole('button', { name: 'Skip' }).click()
    await expect
      .element(s.getByText('Turn on two-step sign-in.'))
      .not.toBeInTheDocument()
    expect(localStorage.getItem('two-step-nudge')).toBe('done')
  })
})
