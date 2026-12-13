import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, ChevronDown, Copy, Download, Laptop } from 'lucide-react'
import type { AccountSummary } from '@/lib/accounts-api'
import {
  ARCFORGE_LINUX_DESKTOP,
  DOWNLOADS,
  type System,
  thisSystem,
  WARP,
} from '@/lib/downloads'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

// Connect a computer to an agent box: the stock OpenClaw app in node mode,
// stock device pairing on the box (worker/routes/devices.ts). An Owner or
// Admin connects their own computer with no approval step; anyone else on
// the box waits for an Owner or Admin (Samuel, 24 November 2026).

type Box = { id: string; label: string; account: string; role: Role }
type Role = AccountSummary['role']
type Request = {
  id: string
  device_id: string
  name: string
  platform: string
  requested_at: number
}
type Device = {
  id: string
  name: string
  platform: string
  connected: boolean
  last_seen: number | null
}
export type Devices = {
  box: string
  url: string
  can_approve: boolean
  checked_at: number | null
  requests: Request[]
  // Owners and Admins: computers refused on this box. They stay refused.
  refused?: { device_id: string; name: string; refused_at: number }[]
  devices: Device[]
  job: { kind: string; state: string } | null
  last: {
    kind: string
    state: string
    at: number
    approved?: string | null
  } | null
}

async function request<T>(
  path: string,
  method = 'GET',
  body?: unknown
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers:
      body === undefined ? undefined : { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(data?.error ?? 'The request failed. Try again.')
  }
  return response.json()
}

export function DownloadButton({ system }: { system: System }) {
  const first = DOWNLOADS[system]
  return (
    <div className='flex'>
      <Button asChild className='rounded-e-none'>
        <a href={first.href} target='_blank' rel='noreferrer'>
          <Download /> Download for {first.label}
        </a>
      </Button>
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <Button
            size='icon'
            aria-label='Other systems'
            className='rounded-s-none border-s border-primary-foreground/20'
          >
            <ChevronDown />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align='end'>
          {(Object.keys(DOWNLOADS) as System[])
            .filter((s) => s !== system)
            .map((s) => (
              <DropdownMenuItem key={s} asChild>
                <a href={DOWNLOADS[s].href} target='_blank' rel='noreferrer'>
                  <Download /> {DOWNLOADS[s].label}: {DOWNLOADS[s].file}
                </a>
              </DropdownMenuItem>
            ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}

function CopyAddress({ url }: { url: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className='flex items-center gap-2'>
      <code className='min-w-0 flex-1 truncate rounded-md bg-muted px-3 py-2 font-mono text-xs'>
        {url}
      </code>
      <Button
        size='icon'
        variant='outline'
        aria-label='Copy the agent address'
        onClick={() => {
          void navigator.clipboard?.writeText(url).then(() => setCopied(true))
        }}
      >
        {copied ? <Check /> : <Copy />}
      </Button>
    </div>
  )
}

function when(ms: number | null) {
  return ms ? new Date(ms).toLocaleString() : 'never'
}

export function BoxDevices({ box }: { box: Box }) {
  const path =
    '/api/accounts/' +
    encodeURIComponent(box.account) +
    '/boxes/' +
    encodeURIComponent(box.id) +
    '/devices'
  const queryKey = ['devices', path]
  const client = useQueryClient()
  const data = useQuery({
    queryKey,
    queryFn: () => request<Devices>(path),
    // A box job takes about a minute: look again while one is open.
    refetchInterval: (q) => (q.state.data?.job ? 15000 : false),
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function act(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
      await client.invalidateQueries({ queryKey })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Request failed.')
    } finally {
      setBusy(false)
    }
  }

  const d = data.data
  const working = !!d?.job
  return (
    <div className='min-w-0 space-y-4 text-sm'>
      {data.isError && (
        <p role='alert' className='text-destructive'>
          Could not load the computers for this agent.
        </p>
      )}
      {d && (
        <>
          <ol className='space-y-4'>
            <Step n={1} title='Sign this computer in to Arc Forge'>
              <Button asChild variant='outline'>
                <a href={WARP.href} target='_blank' rel='noreferrer'>
                  <Download /> Get Cloudflare One (WARP)
                </a>
              </Button>
              <p className='text-xs text-muted-foreground'>
                Install it once. Choose Zero Trust, enter the team name{' '}
                <code className='font-mono'>{WARP.team}</code>, and sign in with
                the same login as this console. Only Arc Forge addresses go
                through it.
              </p>
            </Step>
            <Step n={2} title='Download the OpenClaw app'>
              <DownloadButton system={thisSystem()} />
              <Button asChild variant='outline'>
                <a
                  href={ARCFORGE_LINUX_DESKTOP.wsl}
                  target='_blank'
                  rel='noreferrer'
                >
                  <Download /> Arc Forge Desktop for Windows (WSL)
                </a>
              </Button>
              <Button asChild variant='outline'>
                <a
                  href={ARCFORGE_LINUX_DESKTOP.linux}
                  target='_blank'
                  rel='noreferrer'
                >
                  <Download /> Arc Forge Desktop for Ubuntu
                </a>
              </Button>
              <p className='text-xs text-muted-foreground'>
                <a
                  className='underline underline-offset-2'
                  href={ARCFORGE_LINUX_DESKTOP.installGuide}
                  target='_blank'
                  rel='noreferrer'
                >
                  Installation instructions and checksums
                </a>
              </p>
            </Step>
            <Step n={3} title='Add this agent in the app'>
              <CopyAddress url={d.url} />
              <p className='text-xs text-muted-foreground'>
                Then turn on node mode.
              </p>
            </Step>
            <Step
              n={4}
              title={d.can_approve ? 'Connect this computer' : 'Ask to connect'}
            >
              {d.can_approve ? (
                <>
                  <Button
                    disabled={busy || working}
                    onClick={() =>
                      void act(() => request(path + '/connect', 'POST', {}))
                    }
                  >
                    <Laptop /> Connect this computer
                  </Button>
                  <p className='text-xs text-muted-foreground'>
                    For 10 minutes, the one new computer that asks is connected
                    with no approval step.
                  </p>
                </>
              ) : (
                <p className='text-xs text-muted-foreground'>
                  An Owner or Admin must approve your computer. It shows below
                  as waiting.
                </p>
              )}
            </Step>
          </ol>

          {working && (
            <p role='status' className='text-muted-foreground'>
              {d.job!.kind === 'device-auto'
                ? 'Waiting for your computer to ask. Turn on node mode in the app.'
                : 'The agent box is working on it. This takes about a minute.'}
            </p>
          )}
          {d.last && !working && <LastResult last={d.last} devices={d} />}

          <section aria-label='Waiting computers' className='space-y-2'>
            <div className='flex items-center justify-between gap-2'>
              <h3 className='font-medium'>Waiting for approval</h3>
              <Button
                size='sm'
                variant='ghost'
                disabled={busy || working}
                onClick={() =>
                  void act(() => request(path + '/check', 'POST', {}))
                }
              >
                Check again
              </Button>
            </div>
            {d.requests.length === 0 ? (
              <p className='text-muted-foreground'>
                No computer is waiting. Last check: {when(d.checked_at)}.
              </p>
            ) : (
              <ul className='divide-y rounded-lg border'>
                {d.requests.map((r) => (
                  <li
                    key={r.id}
                    className='flex flex-wrap items-center justify-between gap-2 px-3 py-2'
                  >
                    <span className='min-w-0'>
                      <span className='font-medium'>
                        {r.name || 'Computer'}
                      </span>{' '}
                      <span className='text-muted-foreground'>
                        {r.platform} · asked {when(r.requested_at)}
                      </span>
                    </span>
                    {d.can_approve ? (
                      <span className='flex gap-1'>
                        <Button
                          size='sm'
                          disabled={busy || working}
                          aria-label={`Approve ${r.name}`}
                          onClick={() =>
                            void act(() =>
                              request(path + '/requests/' + r.id, 'POST', {
                                action: 'approve',
                              })
                            )
                          }
                        >
                          Approve
                        </Button>
                        <Button
                          size='sm'
                          variant='ghost'
                          disabled={busy || working}
                          aria-label={`Refuse ${r.name}`}
                          onClick={() =>
                            void act(() =>
                              request(path + '/requests/' + r.id, 'POST', {
                                action: 'refuse',
                              })
                            )
                          }
                        >
                          Refuse
                        </Button>
                      </span>
                    ) : (
                      <span className='text-muted-foreground'>Waiting</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-label='Connected computers' className='space-y-2'>
            <h3 className='font-medium'>Connected computers</h3>
            {d.devices.length === 0 ? (
              <p className='text-muted-foreground'>No computer yet.</p>
            ) : (
              <ul className='divide-y rounded-lg border'>
                {d.devices.map((c) => (
                  <li
                    key={c.id}
                    className='flex flex-wrap items-center justify-between gap-2 px-3 py-2'
                  >
                    <span className='flex min-w-0 items-center gap-2'>
                      <span
                        aria-hidden
                        className={
                          'size-2 shrink-0 rounded-full ' +
                          (c.connected
                            ? 'bg-emerald-500'
                            : 'bg-muted-foreground')
                        }
                      />
                      <span className='truncate font-medium'>
                        {c.name || 'Computer'}
                      </span>
                      <span className='text-muted-foreground'>
                        {c.connected ? 'Online' : 'Offline'}
                      </span>
                    </span>
                    {d.can_approve && (
                      <Button
                        size='sm'
                        variant='ghost'
                        disabled={busy || working}
                        aria-label={`Remove ${c.name}`}
                        onClick={() =>
                          void act(() => request(path + '/' + c.id, 'DELETE'))
                        }
                      >
                        Remove
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
          {d.can_approve && !!d.refused?.length && (
            <section aria-label='Refused computers' className='space-y-2'>
              <h3 className='font-medium'>Refused</h3>
              <p className='text-muted-foreground'>
                A refused computer cannot ask again until you allow it.
              </p>
              <ul className='divide-y rounded-lg border'>
                {d.refused.map((c) => (
                  <li
                    key={c.device_id}
                    className='flex flex-wrap items-center justify-between gap-2 px-3 py-2'
                  >
                    <span className='min-w-0'>
                      <span className='font-medium'>
                        {c.name || 'Computer'}
                      </span>{' '}
                      <span className='text-muted-foreground'>
                        refused {when(c.refused_at)}
                      </span>
                    </span>
                    <Button
                      size='sm'
                      variant='ghost'
                      disabled={busy}
                      aria-label={`Allow ${c.name || 'Computer'} to ask again`}
                      onClick={() =>
                        void act(() =>
                          request(path + '/refusals/' + c.device_id, 'DELETE')
                        )
                      }
                    >
                      Allow again
                    </Button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
      {error && (
        <p role='alert' className='text-destructive'>
          {error}
        </p>
      )}
    </div>
  )
}

function LastResult({
  last,
  devices,
}: {
  last: NonNullable<Devices['last']>
  devices: Devices
}) {
  let text = ''
  if (last.state === 'failed')
    text =
      last.kind === 'devices'
        ? 'The last check did not finish. Check again in a minute.'
        : 'The last change did not finish. Check again, then try again.'
  else if (last.kind === 'device-auto') {
    const name = devices.devices.find((c) => c.id === last.approved)?.name
    text = last.approved
      ? `Connected: ${name || 'your computer'}.`
      : 'No single new computer asked in 10 minutes. Approve it below, or try again.'
  }
  if (!text) return null
  return <p className='text-muted-foreground'>{text}</p>
}

function Step({
  n,
  title,
  children,
}: {
  n: number
  title: string
  children: React.ReactNode
}) {
  return (
    <li className='flex gap-3'>
      <span
        aria-hidden
        className='flex size-6 shrink-0 items-center justify-center rounded-full border font-number text-xs'
      >
        {n}
      </span>
      <div className='min-w-0 flex-1 space-y-2'>
        <p className='font-medium'>{title}</p>
        {children}
      </div>
    </li>
  )
}

// The Agents page opens this from the Create agent menu, beside Pair a
// Local Gateway.
export function ConnectComputerDialog({
  accounts,
  open,
  onOpenChange,
}: {
  accounts: AccountSummary[]
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const boxes = useQuery({
    queryKey: ['device-boxes', accounts.map((a) => a.id).join(',')],
    enabled: open,
    queryFn: async () => {
      const lists = await Promise.all(
        accounts.map(async (a) => {
          const r = await request<{ boxes: { id: string; label: string }[] }>(
            '/api/accounts/' + encodeURIComponent(a.id) + '/boxes'
          )
          return r.boxes.map((b): Box => ({
            ...b,
            account: a.id,
            role: a.role,
          }))
        })
      )
      return lists.flat()
    },
  })
  const [chosen, setChosen] = useState('')
  const list = boxes.data ?? []
  const selected = list.find((b) => b.id === chosen) ?? list[0]
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className='max-h-[90dvh] overflow-y-auto sm:max-w-xl [&>*]:min-w-0'>
        <DialogHeader>
          <DialogTitle className='flex items-center gap-2'>
            <Laptop className='size-5 text-primary' /> Connect a computer
          </DialogTitle>
          <DialogDescription>
            Your agent can then use this computer. Only an Owner or Admin
            approves another person's computer.
          </DialogDescription>
        </DialogHeader>
        {boxes.isError && (
          <p role='alert' className='text-sm text-destructive'>
            Could not load your agents.
          </p>
        )}
        {boxes.isSuccess && !selected && (
          <p className='text-sm text-muted-foreground'>
            You are not on an agent yet. An Owner or Admin can add you.
          </p>
        )}
        {list.length > 1 && selected && (
          <Select value={selected.id} onValueChange={setChosen}>
            <SelectTrigger aria-label='Agent' className='w-full'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {list.map((b) => (
                <SelectItem key={b.id} value={b.id}>
                  {b.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {selected && <BoxDevices key={selected.id} box={selected} />}
      </DialogContent>
    </Dialog>
  )
}
