import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'
import {
  expectConsole,
  freshPage,
  lastMailLink,
  signInUrl,
  useSelfSignUp,
} from './keycloak'

// Self sign-up on the real Keycloak with the arcforge theme, as
// tofu/keycloak sets it when self_registration_enabled is true. A new person
// registers, sets a password, checks their email and lands on the console.

test('the sign-in page has no sign-up link while sign-up is off', async ({
  page,
}) => {
  await page.goto(signInUrl())
  await expect(
    page.getByRole('heading', { name: 'Sign in to Arc Forge' })
  ).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Create an account' })
  ).toBeHidden()
})

test.describe('with sign-up on', () => {
  let restore: () => Promise<void>
  test.beforeAll(async () => {
    restore = await useSelfSignUp()
  })
  test.afterAll(async () => restore())

  test('register, set a password, check the email, land on the console', async ({
    page,
    browser,
  }) => {
    const email = `e2e-${randomUUID().slice(0, 8)}@example.test`
    const pw = `pw-${randomUUID()}`

    await test.step('the sign-in page links to sign-up', async () => {
      await page.goto(signInUrl())
      await page.getByRole('link', { name: 'Create an account' }).click()
      await expect(
        page.getByRole('heading', { name: 'Create your account' })
      ).toBeVisible()
    })

    await test.step('the form takes the email and name only', async () => {
      // Email is the username, and the password comes after the email
      // check is sent, so the form has neither box.
      await expect(page.getByLabel('Username')).toHaveCount(0)
      await expect(page.locator('input[type=password]')).toHaveCount(0)
      const create = page.getByRole('button', { name: 'Create account' })
      await expect(create).toBeDisabled()
      // profile.tf lets only admins edit email; sign-up still takes it.
      await page.getByLabel('Email').fill(email)
      await page.getByLabel('First name').fill('New')
      await page.getByLabel('Last name').fill('Person')
      await create.click()
    })

    await test.step('then a password', async () => {
      await expect(
        page.getByText('Choose a password for your account.')
      ).toBeVisible()
      await page.getByLabel('New Password').fill(pw)
      await page.getByLabel('Confirm password').fill(pw)
      await page.getByRole('button', { name: 'Submit' }).click()
    })

    await test.step('then the email check, and only then the console', async () => {
      await expect(
        page.getByRole('heading', { name: 'Check your email' })
      ).toBeVisible()
      await expect(page.getByText(email)).toBeVisible()
      await page.goto(await lastMailLink(email))
      await expectConsole(page)
    })

    await test.step('the email and password sign in again', async () => {
      const p = await freshPage(browser)
      await p.goto(signInUrl())
      await p.getByLabel('Email').fill(email)
      await p.getByLabel('Password', { exact: true }).fill(pw)
      await p.getByRole('button', { name: 'Sign in', exact: true }).click()
      await expectConsole(p)
    })

    await test.step('the same email cannot register twice', async () => {
      const p = await freshPage(browser)
      await p.goto(signInUrl())
      await p.getByRole('link', { name: 'Create an account' }).click()
      await p.getByLabel('Email').fill(email)
      await p.getByLabel('First name').fill('Other')
      await p.getByLabel('Last name').fill('Person')
      await p.getByRole('button', { name: 'Create account' }).click()
      await expect(p.getByText('Email already exists.')).toBeVisible()
    })
  })
})
