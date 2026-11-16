import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, demo, sendJson } from '@/lib/api'

// The person's own account (ui/worker/routes/me-account.ts). The Worker
// reads it from Keycloak as the person; Keycloak never shows its own page.
export type MeAccount = {
  profile: { email: string; firstName: string; lastName: string }
  methods: { id: string; type: string; label: string; created: number | null }[]
  sessions: {
    id: string
    device: string
    ip: string
    started: number | null
    lastAccess: number | null
    current: boolean
  }[]
  linked: {
    alias: string
    name: string
    connected: boolean
    username: string
  }[]
}

const BASE = '/api/me/account'

// Changes run on the Arc Forge sign-in pages, then come back to this page.
export function actionUrl(
  q: { add: string } | { remove: string } | { link: string }
): string {
  return `${BASE}/action?${new URLSearchParams(q as Record<string, string>)}`
}

const demoAccount: MeAccount = {
  profile: {
    email: 'jordan@acme.example',
    firstName: 'Jordan',
    lastName: 'Lee',
  },
  methods: [
    { id: 'p1', type: 'password', label: '', created: Date.UTC(2026, 10, 1) },
  ],
  sessions: [
    {
      id: 's1',
      device: 'Firefox on Linux',
      ip: '203.0.113.7',
      started: Date.UTC(2026, 10, 16, 9),
      lastAccess: Date.UTC(2026, 10, 16, 10),
      current: true,
    },
  ],
  linked: [
    { alias: 'google', name: 'Google', connected: false, username: '' },
    { alias: 'github', name: 'GitHub', connected: false, username: '' },
  ],
}

export function useMeAccount() {
  return useQuery({
    queryKey: ['me-account'],
    queryFn: async () => {
      if (demo) return demoAccount
      const res = await fetch(BASE, {
        credentials: 'same-origin',
        headers: { accept: 'application/json' },
      })
      // The short-lived token has run out: get a new one, with no page when
      // the person is still signed in, and come back here.
      if (res.status === 401) {
        const { connect } = (await res.json().catch(() => ({}))) as {
          connect?: string
        }
        if (connect?.startsWith('/api/me/account/')) {
          window.location.assign(connect)
          return new Promise<MeAccount>(() => {})
        }
      }
      if (!res.ok) throw new ApiError(res.status)
      return (await res.json()) as MeAccount
    },
    staleTime: 60 * 1000,
  })
}

export function useSignOutDevice() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => sendJson('POST', `${BASE}/sign-out`, { id }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me-account'] }),
  })
}

export function useUnlink() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (alias: string) =>
      sendJson('POST', `${BASE}/unlink`, { alias }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me-account'] }),
  })
}
