import { useEffect, useSyncExternalStore } from 'react'
import { useMe } from '@/lib/api'
import type { Ticket } from '@/lib/support-api'

// Device-local read position. Never store message text or change workflow state.
const changed = 'support-read-change'
const memory = new Map<string, string>()
function subscribe(notify: () => void) {
  window.addEventListener(changed, notify)
  window.addEventListener('storage', notify)
  return () => {
    window.removeEventListener(changed, notify)
    window.removeEventListener('storage', notify)
  }
}
function get(key: string) {
  if (memory.has(key)) return memory.get(key)
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
function save(key: string, value: string) {
  if (!key || get(key) === value) return
  try {
    localStorage.setItem(key, value)
    memory.delete(key)
  } catch {
    memory.set(key, value)
  }
  window.dispatchEvent(new Event(changed))
}
export function useReadState(
  ticket?: Ticket,
  latest = ticket?.latest,
  opened = false
) {
  const me = useMe().data
  const key =
    ticket && me
      ? ['support-read', me.uid ?? me.email, ticket.account, ticket.id].join(
          '/'
        )
      : ''
  const value = useSyncExternalStore(subscribe, () => get(key))
  const id = latest && String(latest.id)
  useEffect(() => {
    if (!opened || !key || !id) return
    const read = () => {
      if (!document.hidden) {
        save(key, id)
        document.removeEventListener('visibilitychange', read)
      }
    }
    document.addEventListener('visibilitychange', read)
    read()
    return () => document.removeEventListener('visibilitychange', read)
  }, [opened, key, id])
  return {
    unread:
      !!id &&
      (value === 'unread/' + id || (latest?.kind === 'staff' && value !== id)),
    markRead: () => {
      if (id) save(key, id)
    },
    markUnread: () => save(key, 'unread/' + id),
  }
}
