import { useSyncExternalStore } from 'react'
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

export const illustrations = Object.keys(shellColors).filter(
  (id) => id !== 'ascii' && id !== 'pixel'
)
const changed = 'console-illustration'
function subscribe(callback: () => void) {
  window.addEventListener(changed, callback)
  window.addEventListener('storage', callback)
  return () => {
    window.removeEventListener(changed, callback)
    window.removeEventListener('storage', callback)
  }
}
// A device preference. Never submit illustration names to the pixel mascot API.
export function useIllustration(claw: Claw) {
  const key = JSON.stringify(['lobsterdex', claw.account ?? null, claw.name])
  const stored = useSyncExternalStore(
    subscribe,
    () => {
      try {
        return localStorage.getItem(key)
      } catch {
        return null
      }
    },
    () => null
  )
  const fallback = agentPalette(claw).id
  const id =
    stored && illustrations.includes(stored)
      ? stored
      : illustrations.includes(fallback)
        ? fallback
        : 'crimson'
  return {
    id,
    saved: !!stored && illustrations.includes(stored),
    shell: shellColors[id as keyof typeof shellColors],
    choose(next: string) {
      if (!illustrations.includes(next)) return false
      try {
        localStorage.setItem(key, next)
        window.dispatchEvent(new Event(changed))
        return true
      } catch {
        return false
      }
    },
  }
}

function recentKey(c: Claw) {
  return JSON.stringify([c.account ?? null, c.name])
}
export function rememberAgent(c: Claw) {
  try {
    localStorage.setItem('last-opened-agent', recentKey(c))
  } catch {
    /* Optional device preference. */
  }
}
export function recentAgent(claws: Claw[]) {
  try {
    const key = localStorage.getItem('last-opened-agent')
    return claws.find((c) => recentKey(c) === key)
  } catch {
    return undefined
  }
}
