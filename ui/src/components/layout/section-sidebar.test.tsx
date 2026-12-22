import '@/styles/index.css'
import { renderRoute } from '@/test/render-route'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'

it('moves the workspace once for a desktop preview without navigating', async () => {
  await page.viewport(1132, 979)
  const screen = await renderRoute('/settings/agents', { claws: [] })
  const previous = localStorage.getItem('section-panel')
  try {
    const hide = screen.getByRole('button', { name: 'Hide Settings' })
    if (previous !== 'closed') await hide.click()
    const main = screen.getByRole('main')
    const start = main.element().getBoundingClientRect().left
    await screen.getByRole('link', { name: 'People', exact: true }).hover()
    await expect
      .element(screen.getByRole('button', { name: 'Pin People' }))
      .toBeVisible()
    expect(main.element().getBoundingClientRect().left - start).toBe(258)
    expect(screen.router.state.location.pathname).toBe('/settings/agents')
    await userEvent.keyboard('{Escape}')
    await expect
      .poll(() => main.element().getBoundingClientRect().left)
      .toBe(start)
  } finally {
    if (previous === null) localStorage.removeItem('section-panel')
    else localStorage.setItem('section-panel', previous)
  }
})

it('opens the tablet rail and panel in a single inset drawer', async () => {
  await page.viewport(826, 979)
  const screen = await renderRoute('/settings/agents', { claws: [] })
  await screen.getByRole('button', { name: 'Open navigation' }).click()
  const drawer = screen.getByRole('dialog', { name: 'Sidebar' })
  await expect.element(drawer).toBeVisible()
  expect(drawer.element().getBoundingClientRect().width).toBeCloseTo(336, 1)
  expect(
    drawer
      .getByRole('navigation', { name: 'Settings' })
      .element()
      .getBoundingClientRect().width
  ).toBeCloseTo(288, 1)
  await userEvent.keyboard('{Escape}')
  await expect.element(drawer).not.toBeInTheDocument()
})
