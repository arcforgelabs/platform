import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { demo, getJson, sendJson, useMe, useClaws } from '@/lib/api'
import { type ClawBackups, useBackups } from '@/lib/console-api'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ReefRpc } from '@/components/reef-rpc'
import { SettingRow } from '../components/content-section'

// Support access (lane #1534): a box Owner or Admin lets Arc Forge support
// use SSH on one agent for a set time, and ends it. The Worker saves the
// grant in Keycloak and queues the short support job
// (worker/routes/support.ts); the box host refuses support after the end
// with no job. It left the agent card menu on 25 Nov 2026 (#1829) and lives
// here, with the other agent settings.

type Support = {
  grant: { until: string | null; reason: string; granted_by: string } | null
  job: { state: string } | null
  events: { actor_uid: string; action: string; at: number }[]
}

const HOUR = 60 * 60 * 1000
// The Worker refuses an end more than 7 days away. The longest choice ends
// 10 minutes before that, so a delay or a fast clock never makes it too long.
const LENGTHS = [
  { label: '4 hours', ms: 4 * HOUR },
  { label: '1 day', ms: 24 * HOUR },
  { label: '3 days', ms: 72 * HOUR },
  { label: '7 days', ms: 168 * HOUR - 10 * 60_000 },
] as const

const path = (box: string) =>
  '/api/claws/' + encodeURIComponent(box) + '/support'

function useSupport(box: string, often: boolean) {
  return useQuery({
    queryKey: ['support', box],
    queryFn: () =>
      demo
        ? Promise.resolve<Support>({ grant: null, job: null, events: [] })
        : getJson<Support>(path(box)),
    // While the dialog is open, or a job waits, look again every 5 seconds.
    // While a grant is open, look every minute, so the row turns Closed
    // soon after the end.
    refetchInterval: (q) =>
      demo
        ? false
        : often || pending(q.state.data?.job)
          ? 5000
          : openUntil(q.state.data)
            ? 60_000
            : false,
  })
}

const pending = (job: Support['job'] | undefined) =>
  job?.state === 'queued' || job?.state === 'running'

// An open grant is one with an end still to come. The host is not asked:
// a saved grant is not proof that SSH works.
function openUntil(s: Support | undefined): Date | null {
  const until = s?.grant?.until
  if (!until) return null
  const end = new Date(until)
  return end.getTime() > Date.now() ? end : null
}

const fmt = (d: Date) =>
  d.toLocaleString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  })

const ACTIONS: Record<string, string> = {
  'support.grant': 'Allowed',
  'support.end': 'Ended',
}

function State({ data }: { data: Support | undefined }) {
  if (!data) return <span className='text-sm text-muted-foreground'>—</span>
  const end = openUntil(data)
  return (
    <span className='flex flex-wrap items-center gap-2 text-sm'>
      {end ? (
        <Badge>Open until {fmt(end)}</Badge>
      ) : (
        <Badge variant='outline'>Closed</Badge>
      )}
      {pending(data?.job) && (
        <span className='text-muted-foreground'>Change waits for the box</span>
      )}
      {data?.job?.state === 'failed' && (
        <span className='text-destructive'>Last change failed</span>
      )}
    </span>
  )
}

function SupportDialog({
  box,
  open,
  onOpenChange,
}: {
  box: ClawBackups
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const query = useSupport(box.claw, open)
  const [length, setLength] = useState<number>(LENGTHS[1].ms)
  const [reason, setReason] = useState('')
  const change = useMutation({
    mutationFn: async (end: boolean) => {
      if (demo)
        throw new Error('The demo changes no access. Use a connected agent.')
      return sendJson(
        end ? 'DELETE' : 'PUT',
        path(box.claw),
        end
          ? undefined
          : {
              until: new Date(Date.now() + length).toISOString(),
              reason: reason.trim(),
            }
      )
    },
    onSuccess: () => setReason(''),
    onSettled: () => query.refetch(),
  })
  const end = openUntil(query.data)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className='max-h-[90dvh] overflow-y-auto'>
        <DialogHeader>
          <DialogTitle className='pe-6'>
            Support access — {box.label}
          </DialogTitle>
          <DialogDescription>
            Let Arc Forge support use SSH on this agent for a set time. This
            does not open the agent's app. You can end it at any time.
          </DialogDescription>
        </DialogHeader>
        {query.isPending ? (
          <p className='text-sm'>Loading…</p>
        ) : query.isError ? (
          <p role='alert' className='text-sm'>
            Cannot read support access. No state is confirmed. Try again.
          </p>
        ) : (
          <div className='grid gap-4'>
            <State data={query.data} />
            <form
              className='grid gap-3'
              onSubmit={(e) => {
                e.preventDefault()
                change.mutate(false)
              }}
            >
              <fieldset className='grid gap-2'>
                <legend className='mb-1 text-sm font-medium'>
                  {end ? 'Change the end to' : 'Allow for'}
                </legend>
                <div className='flex flex-wrap gap-2'>
                  {LENGTHS.map((l) => (
                    <Button
                      key={l.label}
                      type='button'
                      size='sm'
                      variant={length === l.ms ? 'default' : 'outline'}
                      aria-pressed={length === l.ms}
                      onClick={() => setLength(l.ms)}
                    >
                      {l.label}
                    </Button>
                  ))}
                </div>
              </fieldset>
              <Label htmlFor={'support-reason-' + box.claw}>
                Reason (no private details)
              </Label>
              <Input
                id={'support-reason-' + box.claw}
                required
                maxLength={200}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <Button disabled={change.isPending || !reason.trim()}>
                Allow support
              </Button>
            </form>
            {end && (
              <Button
                variant='destructive'
                disabled={change.isPending}
                onClick={() => change.mutate(true)}
              >
                End support access now
              </Button>
            )}
            <p className='text-sm text-muted-foreground'>
              A change takes effect when the box job runs, in about a minute.
              After the end, the box refuses new support connections with no
              job. A session that is open can continue: contact support if it
              must stop.
            </p>
            {change.isSuccess && (
              <p role='status' className='text-sm'>
                Saved. The box job is queued.
              </p>
            )}
            {change.isError && (
              <p role='alert' className='text-sm text-destructive'>
                {change.error.message}
              </p>
            )}
            <div className='grid gap-2'>
              <h3 className='text-sm font-medium'>Last 10 changes</h3>
              {query.data.events.length === 0 ? (
                <p className='text-sm text-muted-foreground'>—</p>
              ) : (
                <ul className='grid gap-1 text-sm'>
                  {query.data.events.map((e, i) => (
                    <li key={i} className='flex justify-between gap-3'>
                      <span>{ACTIONS[e.action] ?? e.action}</span>
                      <span className='text-muted-foreground'>
                        {fmt(new Date(e.at))} · {e.actor_uid.slice(0, 8)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

function AgentSupport({ box }: { box: ClawBackups }) {
  const [open, setOpen] = useState(false)
  const { data } = useSupport(box.claw, false)
  const end = openUntil(data)
  return (
    <div className='flex flex-wrap items-center justify-between gap-3 border-t px-5 py-3'>
      <div className='grid min-w-0 gap-1'>
        <p className='truncate text-sm text-strong'>{box.label}</p>
        <State data={data} />
      </div>
      <Button
        variant='outline'
        size='sm'
        aria-label={
          (end ? 'Change or end' : 'Allow') + ' support access for ' + box.label
        }
        onClick={() => setOpen(true)}
      >
        {end ? 'Change or end' : 'Allow'}
      </Button>
      <SupportDialog box={box} open={open} onOpenChange={setOpen} />
      {box.claw === 'cw42km' && <ReefRpc />}
    </div>
  )
}

// One row per agent the person manages: the Backups list holds only the
// agents where they are an Owner or Admin.
function StagingAccess() {
  const agents = useClaws()
  return (
    <div>
      <SettingRow
        id='support-access'
        label='Support access'
        help='Remote support access is unavailable on local staging machines.'
      />
      {agents.data?.map((agent) => (
        <div
          className='flex items-center justify-between border-t px-5 py-3'
          key={agent.name}
        >
          <span className='text-sm'>{agent.label}</span>
          <Button disabled variant='outline' size='sm'>
            Unavailable
          </Button>
        </div>
      ))}
    </div>
  )
}

export function SupportAccess() {
  return useMe().data?.localStaging ? (
    <StagingAccess />
  ) : (
    <ManagedSupportAccess />
  )
}

function ManagedSupportAccess() {
  const { data, isPending, isError } = useBackups()
  return (
    <div>
      <SettingRow
        id='support-access'
        label='Support access'
        help='Let Arc Forge support use SSH on an agent for up to 7 days.'
      />
      {isPending ? (
        <p className='border-t px-5 py-3 text-sm text-muted-foreground'>—</p>
      ) : isError ? (
        <p role='alert' className='border-t px-5 py-3 text-sm'>
          Cannot read your agents. Try again.
        </p>
      ) : !data?.length ? (
        <p className='border-t px-5 py-3 text-sm text-muted-foreground'>
          No agents you manage.
        </p>
      ) : (
        data.map((b) => <AgentSupport key={b.claw} box={b} />)
      )}
    </div>
  )
}
