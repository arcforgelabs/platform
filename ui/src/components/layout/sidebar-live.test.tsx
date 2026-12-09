import { renderRoute } from '@/test/render-route'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'

it('keeps a hover preview open when the status button is activated', async () => {
  await page.viewport(1000, 800)
  const screen = await renderRoute('/settings/agents', { claws: [] })
  const trigger = screen.getByRole('button', { name: /Show status/ })
  await expect.element(trigger).toBeVisible()
  const button = trigger.element() as HTMLButtonElement
  button.dispatchEvent(
    new PointerEvent('pointerover', { bubbles: true, pointerType: 'mouse' })
  )
  const drawer = screen.getByRole('dialog', { name: 'Agent status' })
  await expect.element(drawer).toBeVisible()

  button.focus()
  await userEvent.keyboard('{Enter}')
  await expect.element(trigger).toHaveAttribute('aria-expanded', 'true')
  await expect.element(trigger).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  await expect.element(drawer).not.toBeInTheDocument()
  await expect.element(trigger).toHaveFocus()

  await userEvent.keyboard('{Enter}')
  await expect.element(drawer).toBeVisible()
  await userEvent.keyboard('{Tab}')
  await expect.element(drawer).not.toBeInTheDocument()
  await expect.element(trigger).not.toHaveFocus()
})
