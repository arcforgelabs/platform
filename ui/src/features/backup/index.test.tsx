import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Claw } from '@/lib/api'

const claws: Claw[] = [
  {
    name: 'c7k2mq',
    label: 'Acme assistant',
    url: 'https://c7k2mq.example.test/',
    status: 'online',
  },
]

const shape = /^([0-9A-HJKMNP-TV-Z]{5}-){7}[0-9A-HJKMNP-TV-Z]{5}$/

describe('Backup passphrase page', () => {
  afterEach(() => vi.restoreAllMocks())

  it('makes the passphrase in the browser and sends or stores it nowhere', async () => {
    const fetchSpy = vi.spyOn(window, 'fetch')
    const s = await renderRoute('/backup/c7k2mq', { claws })
    await s.getByRole('button', { name: 'Make a passphrase' }).click()
    const out = s.getByLabelText('Your backup passphrase')
    await expect.element(out).toBeVisible()
    const passphrase = out.element().textContent ?? ''
    expect(passphrase).toMatch(shape)

    const sent = fetchSpy.mock.calls.map((c) => JSON.stringify(c)).join('\n')
    expect(sent).not.toContain(passphrase)
    const kept = [localStorage, sessionStorage]
      .flatMap((st) => Object.keys(st).map((k) => st.getItem(k) ?? ''))
      .join('\n')
    expect(kept).not.toContain(passphrase)
    expect(document.cookie).not.toContain(passphrase)
  })

  it('checks the saved copy before it gives the paste step', async () => {
    const s = await renderRoute('/backup/c7k2mq', { claws })
    await expect.element(s.getByLabelText('Last 5 characters')).toBeDisabled()
    await s.getByRole('button', { name: 'Make a passphrase' }).click()
    const passphrase =
      s.getByLabelText('Your backup passphrase').element().textContent ?? ''
    await s.getByLabelText('I saved it in a safe place').click()
    const paste = s.getByRole('button', { name: 'Copy passphrase' }).last()
    await expect.element(paste).toBeDisabled()
    await s.getByLabelText('Last 5 characters').fill('WRONG')
    await expect.element(paste).toBeDisabled()
    await s
      .getByLabelText('Last 5 characters')
      .fill(passphrase.slice(-5).toLowerCase())
    await expect.element(s.getByText('Correct')).toBeVisible()
    await expect.element(paste).toBeEnabled()
  })

  it('opens the stock Secrets page of this claw and names the entry', async () => {
    const s = await renderRoute('/backup/c7k2mq', { claws })
    const open = s.getByRole('link', { name: /Open Secrets in Acme assistant/ })
    await expect
      .element(open)
      .toHaveAttribute('href', 'https://c7k2mq.example.test/settings/secrets')
    await expect.element(open).toHaveAttribute('target', '_blank')
    await expect
      .element(s.getByText('OPENCLAW_STORAGE_PASSPHRASE'))
      .toBeVisible()
  })

  it('says so when the claw is not one of mine', async () => {
    const s = await renderRoute('/backup/someone-else', { claws })
    await expect.element(s.getByText(/No claw with this name/)).toBeVisible()
  })

  it('is one click from the claw card', async () => {
    const s = await renderRoute('/', { claws })
    await expect
      .element(s.getByRole('link', { name: 'Backup passphrase' }))
      .toHaveAttribute('href', '/backup/c7k2mq')
  })
})
