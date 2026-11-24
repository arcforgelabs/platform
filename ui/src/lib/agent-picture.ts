import { useSyncExternalStore } from 'react'

// The picture on each agent card, chosen in Settings, Appearance, and kept on
// this device as the theme is (Samuel, 24 Nov 2026). Pixel, the mascot with
// hover rain, is the default.
export const AGENT_PICTURES = [
  'ascii',
  'pixel',
  'lobsterdex',
  'openclaw',
] as const
export type AgentPicture = (typeof AGENT_PICTURES)[number]

const KEY = 'agent-picture'
const listeners = new Set<() => void>()

function read(): AgentPicture {
  try {
    const v = localStorage.getItem(KEY)
    return AGENT_PICTURES.includes(v as AgentPicture)
      ? (v as AgentPicture)
      : 'pixel'
  } catch {
    return 'pixel'
  }
}

export function setAgentPicture(v: AgentPicture) {
  try {
    localStorage.setItem(KEY, v)
  } catch {
    // The choice then lasts until the page reloads.
  }
  current = v
  listeners.forEach((l) => l())
}

let current: AgentPicture | undefined

export function useAgentPicture(): AgentPicture {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => (current ??= read()),
    () => 'pixel'
  )
}
