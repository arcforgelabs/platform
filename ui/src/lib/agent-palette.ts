import shellColors from '../../vendor/openclaw-lobsterdex/shell-colors.json'
import type { Claw } from './api'

// The image and its backdrop share the same validated upstream palette.
export function agentPalette(claw: Claw) {
  const requested = claw.appearance?.palette ?? 'crimson'
  const id = Object.prototype.hasOwnProperty.call(shellColors, requested)
    ? requested
    : 'crimson'
  return { id, shell: shellColors[id as keyof typeof shellColors] }
}
