import { expect, it } from 'vitest'
import { portraitColors } from '@/lib/agent-palette'

it.each([
  ['#241214', 'dark', true],
  ['#241214', 'light', false],
  ['#dce6f0', 'light', true],
  ['#dce6f0', 'dark', false],
  ['#ff4f40', 'dark', false],
] as const)('adapts %s in %s mode', (shell, theme, needed) => {
  const colors = portraitColors(shell)
  const el = document.createElement('div')
  el.style.colorScheme = theme
  el.style.backgroundColor = colors.matte
  el.style.color = colors.shell
  const reference = document.createElement('div')
  reference.style.color = shell
  document.body.append(el, reference)
  try {
    expect(getComputedStyle(el).backgroundColor !== 'rgba(0, 0, 0, 0)').toBe(
      needed
    )
    expect(
      getComputedStyle(el).color !== getComputedStyle(reference).color
    ).toBe(needed)
  } finally {
    el.remove()
    reference.remove()
  }
})
