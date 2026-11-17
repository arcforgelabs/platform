import { useMutation, useQueryClient } from '@tanstack/react-query'
import { demo, sendJson } from './api'
import { type ClawBackups } from './console-api'

// Turn on or off, back up now, restore, delete and export. The Worker
// (worker/routes/backups.ts) only records the ask; the gateway's backup
// runner runs the stock OpenClaw backup command on the claw and reports
// back. Demo mode changes the cached list instead.
type Client = ReturnType<typeof useQueryClient>
type Asked = { request: string; state: 'queued' }

function update(
  client: Client,
  claw: string,
  change: (b: ClawBackups) => ClawBackups
) {
  client.setQueryData<ClawBackups[]>(['backups'], (all) =>
    (all ?? []).map((b) => (b.claw === claw ? change(b) : b))
  )
}

// Live: record the ask, then read the list again so the page shows the job.
function live(client: Client) {
  return {
    onSettled: () => client.invalidateQueries({ queryKey: ['backups'] }),
  }
}

const point = (claw: string, kind: 'manual' | 'before-restore') => {
  const at = new Date().toISOString()
  return { id: `${claw}-${kind}-${at}`, at, kind }
}

const path = (claw: string, rest = '') =>
  `/api/backups/${encodeURIComponent(claw)}${rest}`

// Every plan has backups, on by default. The customer may turn them off.
export function useSetBackups() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ claw, on }: { claw: string; on: boolean }) => {
      if (!demo) return sendJson<Asked>('POST', path(claw), { on })
      update(client, claw, (b) => ({ ...b, state: on ? 'on' : 'off' }))
    },
    ...live(client),
  })
}

export function useBackUpNow() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (claw: string) => {
      if (!demo) return sendJson<Asked>('POST', path(claw, '/now'))
      update(client, claw, (b) => ({
        ...b,
        points: [point(claw, 'manual'), ...b.points],
      }))
    },
    ...live(client),
  })
}

// The Worker checks the typed name again: confirm is what the person typed.
export function useRestore() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({
      claw,
      point: id,
      confirm,
    }: {
      claw: string
      point: string
      confirm: string
    }) => {
      if (!demo)
        return sendJson<Asked>('POST', path(claw, '/restore'), {
          point: id,
          confirm,
        })
      const safety = point(claw, 'before-restore')
      update(client, claw, (b) => ({
        ...b,
        points: [safety, ...b.points],
        restore: { state: 'running', point: id, at: safety.at },
      }))
    },
    ...live(client),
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
      if (!demo)
        return sendJson<Asked>(
          'DELETE',
          path(claw, id ? `/${encodeURIComponent(id)}` : '')
        )
      update(client, claw, (b) =>
        id
          ? { ...b, points: b.points.filter((p) => p.id !== id) }
          : { ...b, state: 'off', points: [], restore: undefined }
      )
    },
    ...live(client),
  })
}

// Export: a fresh plain archive of the claw as it is now (stock `openclaw
// backup create`), on every plan, whether backups are on or off. Box keys
// stay on the box. When the runner is done, the Backups page shows a
// download link that works for one day.
export function useExportClaw() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (claw: string) => {
      if (!demo)
        return sendJson<Asked>(
          'POST',
          `/api/claws/${encodeURIComponent(claw)}/export`
        )
      update(client, claw, (b) => ({
        ...b,
        export: { id: 'demo', state: 'queued', at: new Date().toISOString() },
      }))
    },
    ...live(client),
  })
}

export const exportLink = (claw: string, request: string) =>
  `/api/claws/${encodeURIComponent(claw)}/export/${encodeURIComponent(request)}`
