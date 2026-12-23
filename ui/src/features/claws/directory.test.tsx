import '@/styles/index.css'
import { renderRoute } from '@/test/render-route'
import { expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'

vi.mock('@/lib/console-preview', () => ({ consolePreview: true }))
it('keeps compact Directory cards at every width and switches to Board', async () => {
  const { innerWidth, innerHeight } = window
  localStorage.setItem('agents-view', 'list')
  try {
    const s = await renderRoute('/agents', {
      claws: [
        {
          name: 'acme',
          label: 'Acme assistant',
          url: 'https://acme.example.test/',
          status: 'online',
        },
      ],
    })
    await expect
      .element(s.getByRole('tablist', { name: 'View' }))
      .not.toBeInTheDocument()
    await expect
      .element(s.getByRole('button', { name: 'Directory' }))
      .toHaveAttribute('aria-pressed', 'true')
    for (const width of [1467, 602, 375, 320]) {
      await page.viewport(width, 900)
      const card = s
        .getByRole('link', { name: 'Open Acme assistant' })
        .element()
        .closest('[data-slot="card"]')!
      expect(
        card.querySelector('.agent-artwork')!.getBoundingClientRect().right
      ).toBeLessThan(card.querySelector('h3')!.getBoundingClientRect().left)
      expect(card.scrollWidth).toBeLessThanOrEqual(card.clientWidth)
    }
    await s.getByRole('button', { name: 'Portfolio' }).click()
    await expect
      .element(s.getByRole('button', { name: 'Portfolio' }))
      .toHaveAttribute('aria-pressed', 'true')
    await expect
      .element(s.getByRole('link', { name: 'Open Acme assistant' }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Board' }).click()
    await expect
      .element(s.getByRole('heading', { name: /Online/ }))
      .toBeVisible()
  } finally {
    localStorage.removeItem('agents-view')
    await page.viewport(innerWidth, innerHeight)
  }
})
