import { useMutation, useQueryClient } from '@tanstack/react-query'
import { demo } from './api'
import { type ClawBackups } from './console-api'

// Turn on or off, back up now, restore, delete, download and export. The
// Worker routes come later (platform#1052): the console records the request,
// the gateway runs stock OpenClaw backup commands on the claw. Until then
// only demo mode answers.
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

const point = (claw: string, kind: 'manual' | 'before-restore') => {
  const at = new Date().toISOString()
  return { id: `${claw}-${kind}-${at}`, at, kind }
}

// Every plan has backups, on by default. The customer may turn them off.
export function useSetBackups() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ claw, on }: { claw: string; on: boolean }) => {
      if (!demo) notConnected()
      update(client, claw, (b) => ({ ...b, state: on ? 'on' : 'off' }))
    },
  })
}

export function useBackUpNow() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (claw: string) => {
      if (!demo) notConnected()
      update(client, claw, (b) => ({
        ...b,
        points: [point(claw, 'manual'), ...b.points],
      }))
    },
  })
}

export function useRestore() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({
      claw,
      point: id,
    }: {
      claw: string
      point: string
    }) => {
      if (!demo) notConnected()
      const safety = point(claw, 'before-restore')
      update(client, claw, (b) => ({
        ...b,
        points: [safety, ...b.points],
        restore: { state: 'running', point: id, at: safety.at },
      }))
    },
  })
}

// One backup, or all of them (which also turns backups off).
export function useDeleteBackups() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({
      claw,
      point: id,
    }: {
      claw: string
      point?: string
    }) => {
      if (!demo) notConnected()
      update(client, claw, (b) =>
        id
          ? { ...b, points: b.points.filter((p) => p.id !== id) }
          : { ...b, state: 'off', points: [], restore: undefined }
      )
    },
  })
}

// A plain OpenClaw backup archive (stock `openclaw backup create`) the
// customer can keep or take to another host. Live, the Worker returns a
// short-lived download link.
export function useDownloadBackup() {
  return useMutation({
    mutationFn: async (_: { claw: string; point: string }) => {
      if (!demo) notConnected()
    },
  })
}

// Export: a fresh archive of the claw as it is now, on every plan, whether
// backups are on or off.
export function useExportClaw() {
  return useMutation({
    mutationFn: async (_: string) => {
      if (!demo) notConnected()
    },
  })
}
