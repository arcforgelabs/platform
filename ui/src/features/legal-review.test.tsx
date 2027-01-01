import { it, expect, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { sendJson } from '@/lib/api'
import { LegalReview } from './legal-review'

vi.mock('@/lib/api', () => ({
  signOutUrl: '/auth/sign-out',
  sendJson: vi.fn(),
}))
it('requires an explicit choice, keeps cookies separate and lets the user leave on failure', async () => {
  const review = {
    termsVersion: '2027.1.1',
    useVersion: '2027.1.2',
    terms: 'e5148ac96a',
    use: '419f970141',
    privacy: 'dc283650ef',
    issuer: 'example',
    uid: 'demo',
    statement: 'I agree to the Terms of Service and the Acceptable Use Policy.',
  }
  const s = await render(
    <LegalReview email='alex@example.org' review={review} />
  )
  await expect.element(s.getByText('Version 2027.1.1')).toBeVisible()
  await expect.element(s.getByText('Version 2027.1.2')).toBeVisible()
  expect(s.container.textContent).not.toMatch(/e5148ac96a|419f970141/)
  const button = s.getByRole('button', { name: 'Agree and continue' })
  await expect.element(button).toBeDisabled()
  const consent = { APIReady: true, modal: false }
  vi.stubGlobal('zaraz', { consent })
  try {
    await s.getByText('Cookie choices').click()
    expect(consent.modal).toBe(true)
    expect(sendJson).not.toHaveBeenCalled()
  } finally {
    vi.unstubAllGlobals()
  }
  vi.mocked(sendJson).mockRejectedValueOnce(new Error())
  await s.getByRole('checkbox').click()
  await button.click()
  expect(sendJson).toHaveBeenCalledWith('POST', '/api/me/legal', {
    ...review,
    agree: true,
  })
  await expect.element(s.getByRole('alert')).toBeVisible()
  await expect.element(button).toBeDisabled()
  await expect
    .element(s.getByText('Sign out'))
    .toHaveAttribute('href', '/auth/sign-out')
})
