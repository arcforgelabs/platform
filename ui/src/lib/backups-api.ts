import { useMutation, useQueryClient } from '@tanstack/react-query'
import { demo } from './api'
import { type ClawBackups } from './console-api'

// Turn on and restore. The Worker routes come later (platform#1050 plan):
// the console records the request, the gateway runs it on the claw. Until
// then only demo mode answers.
function notConnected(): never {
  throw new Error(
    'Backups are not connected yet. Try again after the service is connected.'
  )
}

function update(
  client: ReturnType<typeof useQueryClient>,
  claw: string,
  change: (b: ClawBackups) => ClawBackups
) {
  client.setQueryData<ClawBackups[]>(['backups'], (all) =>
    (all ?? []).map((b) => (b.claw === claw ? change(b) : b))
  )
}

export function useTurnOnBackups() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (claw: string) => {
      if (!demo) notConnected()
      update(client, claw, (b) => ({ ...b, state: 'on', included: true }))
    },
  })
}

export function useRestore() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ claw, point }: { claw: string; point: string }) => {
      if (!demo) notConnected()
      const at = new Date().toISOString()
      update(client, claw, (b) => ({
        ...b,
        points: [
          { id: `${claw}-safety-${at}`, at, kind: 'before-restore' },
          ...b.points,
        ],
        restore: { state: 'running', point, at },
      }))
    },
  })
}
