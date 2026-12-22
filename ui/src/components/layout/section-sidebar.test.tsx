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
    const workspace = main.element().closest('[data-slot="sidebar-inset"]')!
    const radius = () => getComputedStyle(workspace).borderStartStartRadius
    const closedRadius = radius()
    expect(closedRadius).not.toBe('0px')
    const start = main.element().getBoundingClientRect().left
    await screen.getByRole('link', { name: 'People', exact: true }).hover()
    await expect
      .element(screen.getByRole('button', { name: 'Pin People' }))
      .toBeVisible()
    expect(main.element().getBoundingClientRect().left - start).toBe(258)
    const panel = document.getElementById('section-panel')!
    expect(panel.getBoundingClientRect().right).toBe(
      workspace.getBoundingClientRect().left
    )
    expect(getComputedStyle(panel).backgroundColor).not.toBe(
      getComputedStyle(workspace).backgroundColor
    )
    expect(radius()).toBe('0px')
    expect(getComputedStyle(workspace).borderEndStartRadius).toBe('0px')
    expect(screen.router.state.location.pathname).toBe('/settings/agents')
    await userEvent.keyboard('{Escape}')
    await expect
      .poll(() => main.element().getBoundingClientRect().left)
      .toBe(start)
    expect(radius()).toBe(closedRadius)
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

it('keeps one navigation entry and one create action across drawer breakpoints', async () => {
  await page.viewport(826, 979)
  const screen = await renderRoute('/agents', { claws: [] })
  const menu = screen.getByRole('button', { name: 'Open navigation' })
  const drawer = screen.getByRole('dialog', { name: 'Sidebar' })
  await expect.element(menu).toBeVisible()
  await expect
    .element(screen.getByRole('tablist', { name: 'View' }))
    .toBeVisible()
  await expect
    .element(screen.getByRole('button', { name: /Filter by status/ }))
    .toBeVisible()
  await expect
    .element(screen.getByRole('button', { name: 'More ways to add an agent' }))
    .toBeVisible()
  for (const [width, height, bar] of [
    [320, 979, 54],
    [390, 979, 54],
    [640, 979, 54],
    [641, 979, 58],
    [767, 979, 58],
    [768, 979, 58],
    [826, 979, 58],
    [900, 979, 58],
    [932, 460, 54],
  ]) {
    await page.viewport(width, height)
    await expect
      .poll(() => menu.element().closest('header')?.offsetHeight)
      .toBe(bar)
    expect(menu.elements()).toHaveLength(1)
    expect(document.querySelectorAll('a[href="/create-agent"]')).toHaveLength(1)
  }
  await menu.click()
  await expect.element(drawer).toBeVisible()
  await page.viewport(901, 979)
  await expect.element(drawer).not.toBeInTheDocument()
  await expect.element(menu).not.toBeInTheDocument()
  await page.viewport(900, 979)
  await expect.element(menu).toBeVisible()
  await expect.element(drawer).not.toBeInTheDocument()
})
