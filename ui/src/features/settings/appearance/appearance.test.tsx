import { renderRoute } from '@/test/render-route'
import { beforeEach, describe, expect, it } from 'vitest'
import { userEvent } from 'vitest/browser'
import { THEME_STORAGE_KEY } from '@/lib/theme'

const root = document.documentElement

describe('Appearance', () => {
  beforeEach(() => localStorage.removeItem(THEME_STORAGE_KEY))

  it('starts on Knot dark, switches theme and mode at once and keeps them', async () => {
    const s = await renderRoute('/settings/appearance', {})
    await expect
      .element(s.getByRole('button', { name: 'Knot' }))
      .toHaveAttribute('aria-pressed', 'true')
    await expect.poll(() => root.dataset.theme).toBe('openknot')

    await userEvent.click(s.getByRole('button', { name: 'Tide' }))
    await userEvent.click(s.getByRole('tab', { name: 'Light' }))

    await expect.poll(() => root.dataset.theme).toBe('tide-light')
    expect(root.dataset.themeMode).toBe('light')
    // The palette stylesheet is loaded, so the upstream tokens apply.
    expect(getComputedStyle(root).getPropertyValue('--accent').trim()).not.toBe(
      ''
    )
    expect(JSON.parse(localStorage.getItem(THEME_STORAGE_KEY) ?? '{}')).toEqual(
      { theme: 'tide', themeMode: 'light' }
    )
  })
})
