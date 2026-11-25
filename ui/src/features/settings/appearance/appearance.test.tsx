import { renderRoute } from '@/test/render-route'
import { beforeEach, describe, expect, it } from 'vitest'
import { userEvent } from 'vitest/browser'
import { THEME_STORAGE_KEY } from '@/lib/theme'

const root = document.documentElement

describe('Appearance', () => {
  beforeEach(() => localStorage.removeItem(THEME_STORAGE_KEY))

  it('keeps the Arc Forge theme and switches light and dark only', async () => {
    localStorage.setItem(
      THEME_STORAGE_KEY,
      JSON.stringify({ theme: 'tide', themeMode: 'dark' })
    )
    const s = await renderRoute('/settings/appearance', {})
    // A theme family saved before 24 Nov 2026 is ignored.
    await expect.poll(() => root.dataset.theme).toBe('openknot')
    await expect
      .element(s.getByRole('button', { name: 'Tide' }))
      .not.toBeInTheDocument()

    await userEvent.click(s.getByRole('radio', { name: 'Light' }))

    await expect.poll(() => root.dataset.theme).toBe('openknot-light')
    expect(root.dataset.themeMode).toBe('light')
    expect(JSON.parse(localStorage.getItem(THEME_STORAGE_KEY) ?? '{}')).toEqual(
      { theme: 'knot', themeMode: 'light' }
    )
  })

  it('sets the agent card picture on this device, in Settings > Agents', async () => {
    const s = await renderRoute('/settings/agents', {})
    await expect
      .element(s.getByRole('radio', { name: 'Pixel art' }))
      .toHaveAttribute('aria-checked', 'true')
    await expect
      .element(s.getByRole('radio', { name: /OpenClaw picture/ }))
      .toBeDisabled()
    await expect
      .element(s.getByRole('tab', { name: 'Drift' }))
      .not.toBeInTheDocument()
    await userEvent.click(s.getByRole('radio', { name: 'ASCII art' }))
    await expect
      .element(s.getByRole('radio', { name: 'ASCII art' }))
      .toHaveAttribute('aria-checked', 'true')
    expect(localStorage.getItem('agent-picture')).toBe('ascii')
    // ASCII blobs can drift.
    await userEvent.click(s.getByRole('tab', { name: 'Drift' }))
    expect(localStorage.getItem('agent-picture-blobs')).toBe('drift')
    await userEvent.click(s.getByRole('tab', { name: 'Still' }))
    await userEvent.click(s.getByRole('radio', { name: 'Pixel art' }))
    for (const key of ['agent-picture', 'agent-picture-blobs'])
      localStorage.removeItem(key)
  })
})
