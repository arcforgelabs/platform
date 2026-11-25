import { test, expect } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  page.on('request', (request) => {
    expect(['GET', 'HEAD', 'OPTIONS']).toContain(request.method())
  })
})

test('invite and seat count survive stale navigation until reload', async ({
  page,
}) => {
  await page.goto('/team')
  await page.getByRole('button', { name: 'Invite', exact: true }).click()
  await page
    .getByLabel('Email', { exact: true })
    .fill('lifetime@invite.example')
  await page
    .getByRole('button', { name: 'Preview invite', exact: true })
    .click()
  await expect(
    page.getByText('5 of 10 seats used.', { exact: true })
  ).toBeVisible()
  await page.waitForTimeout(11_500)
  // Billing sits in the Usage and billing section's own sidebar.
  await page
    .getByRole('link', { name: 'Usage and billing', exact: true })
    .click()
  await page.getByRole('link', { name: 'Billing', exact: true }).click()
  await page.getByRole('heading', { name: /^Billing/ }).waitFor()
  await page.getByRole('link', { name: 'Team', exact: true }).click()
  await page.waitForLoadState('networkidle')
  await expect(
    page.getByText('lifetime@invite.example', { exact: true })
  ).toBeVisible()
  await expect(
    page.getByText('5 of 10 seats used.', { exact: true })
  ).toBeVisible()
  await page.reload()
  await expect(
    page.getByText('4 of 10 seats used.', { exact: true })
  ).toBeVisible()
  await expect(
    page.getByText('lifetime@invite.example', { exact: true })
  ).toHaveCount(0)
})

test('model choice survives stale navigation and reopen until reload', async ({
  page,
}) => {
  await page.goto('/billing')
  const settings = page.getByRole('button', {
    name: 'Model settings',
    exact: true,
  })
  await settings.click()
  await page.getByRole('radio', { name: /^Both/ }).check()
  await page
    .getByRole('button', { name: 'Preview choice', exact: true })
    .click()
  await expect(
    page.getByText('Demo choice saved for this page session only.')
  ).toBeVisible()
  await page.waitForTimeout(11_500)
  await page.getByRole('link', { name: 'Team', exact: true }).click()
  await page.getByRole('heading', { name: /^Team/ }).waitFor()
  // Billing sits in the Usage and billing section's own sidebar.
  await page
    .getByRole('link', { name: 'Usage and billing', exact: true })
    .click()
  await page.getByRole('link', { name: 'Billing', exact: true }).click()
  await settings.click()
  await page.waitForLoadState('networkidle')
  await settings.click()
  await settings.click()
  await expect(page.getByRole('radio', { name: /^Both/ })).toBeChecked()
  await page.reload()
  await settings.click()
  await expect(
    page.getByRole('radio', { name: /^Included plan/ })
  ).toBeChecked()
})
