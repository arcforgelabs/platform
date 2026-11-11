import { renderRoute } from '@/test/render-route'
import { describe, expect, it } from 'vitest'

const me = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: 'https://accounts.example.test/realms/arcforge/account',
}

describe('Sign-in and security page', () => {
  it("opens the sign-in service's Signing in page", async () => {
    const s = await renderRoute('/settings/security', { me })
    await expect
      .element(s.getByRole('heading', { name: 'Sign-in and security' }))
      .toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'Manage sign-in' }))
      .toHaveAttribute(
        'href',
        'https://accounts.example.test/realms/arcforge/account/account-security/signing-in'
      )
  })

  it('says so when the sign-in service is not connected', async () => {
    const s = await renderRoute('/settings/security', {})
    await expect
      .element(
        s.getByText('Sign-in settings are not connected yet.', { exact: false })
      )
      .toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'Manage sign-in' }))
      .not.toBeInTheDocument()
  })

  it('is where Settings opens', async () => {
    const s = await renderRoute('/settings', { me })
    await expect
      .element(s.getByRole('link', { name: 'Manage sign-in' }))
      .toBeVisible()
  })
})
