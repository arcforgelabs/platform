import { useSyncExternalStore } from 'react'
import shellColors from '../../vendor/openclaw-lobsterdex/shell-colors.json'
import type { Claw } from './api'
import { useScope } from './organisation-context'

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

export function useHomeAgent(uid?: string, account?: string) {
  const { id } = useScope()
  const key = (kind: string) =>
    JSON.stringify(['home-agent', uid, id ?? account, kind])
  const read = (kind: string) => {
    try {
      return uid ? localStorage.getItem(key(kind)) : null
    } catch {
      return null
    }
  }
  function write(kind: string, name: string | null) {
    if (!uid) return false
    try {
      if (name) localStorage.setItem(key(kind), name)
      else localStorage.removeItem(key(kind))
      window.dispatchEvent(new Event(changed))
      return true
    } catch {
      return false
    }
  }
  const primary = useSyncExternalStore(
    subscribe,
    () => read('primary'),
    () => null
  )
  const recent = useSyncExternalStore(
    subscribe,
    () => read('recent'),
    () => null
  )
  return {
    primary,
    recent,
    setPrimary: (name: string | null) => write('primary', name),
    remember: (name: string) => write('recent', name),
  }
}
