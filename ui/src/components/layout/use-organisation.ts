import { useEffect } from 'react'
import { useLocation } from '@tanstack/react-router'
import { useMe } from '@/lib/api'

// Keep the organisation for this tab and viewer. An explicit link always
// wins, including one that no longer belongs to the current viewer.
export function useOrganisation() {
  const { data: me, error } = useMe()
  const { pathname, search } = useLocation()
  const scoped = [
    '/team',
    '/activity',
    '/support',
    '/systems',
    '/usage',
  ].includes(pathname)
  const accounts = error ? [] : (me?.accounts ?? [])
  const key = me?.uid ? 'selected-organisation:' + me.uid : undefined
  const linked =
    scoped &&
    'account' in search &&
    typeof search.account === 'string' &&
    /^c[0-9a-hjkmnp-tv-z]{5}$/.test(search.account)
      ? search.account
      : pathname === '/systems' && 'account' in search
        ? ''
        : undefined
  let saved: string | null = null
  try {
    if (key) saved = sessionStorage.getItem(key)
  } catch {
    /* storage disabled */
  }
  const pinned = pathname === '/systems' ? me?.pilotAccount : undefined
  const requested =
    pinned ??
    linked ??
    (scoped && accounts.some((a) => a.id === saved)
      ? (saved ?? undefined)
      : undefined)
  const active =
    requested === undefined
      ? accounts[0]
      : accounts.find((a) => a.id === requested)
  useEffect(() => {
    if (!key || !active || active.id !== linked || pinned) return
    try {
      sessionStorage.setItem(key, active.id)
    } catch {
      /* The URL still carries the selection. */
    }
  }, [key, active, linked, pinned])
  return { active, accounts, scoped: scoped && !pinned, requested }
}
