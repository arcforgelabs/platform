import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Cable, Download, Unplug } from 'lucide-react'
import type { AccountSummary } from '@/lib/accounts-api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'

type Paired = { id: string; name: string; paired_at: number }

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
    throw new Error(data?.error ?? 'The Local Gateway request failed.')
  }
  return response.json()
}

export function LocalGateway({
  account,
  accountName,
  canManage,
}: {
  account: string
  accountName: string
  canManage: boolean
}) {
  const path =
    '/api/accounts/' + encodeURIComponent(account) + '/local-gateways'
  const queryKey = ['local-gateways', account, path]
  const client = useQueryClient()
  const list = useQuery({ queryKey, queryFn: () => request<Paired[]>(path) })
  const [pairing, setPairing] = useState('')
  const [proof, setProof] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function act(action: () => Promise<void>) {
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

  return (
    <section
      className='min-w-0 space-y-4'
      aria-label={`Local Gateways for ${accountName}`}
    >
      {list.isError && (
        <p role='alert' className='text-sm text-destructive'>
          Could not load Local Gateways.
        </p>
      )}
      {!!list.data?.length && (
        <ul className='divide-y rounded-lg border'>
          {list.data.map((gateway) => (
            <li
              key={gateway.id}
              className='flex items-center justify-between gap-3 px-3 py-2 text-sm'
            >
              <span className='flex min-w-0 items-center gap-2'>
                <span
                  aria-hidden
                  className='size-2 shrink-0 rounded-full bg-emerald-500'
                />
                <span className='truncate font-medium'>{gateway.name}</span>
                <span className='text-muted-foreground'>Paired</span>
              </span>
              {canManage && (
                <Button
                  size='sm'
                  variant='ghost'
                  disabled={busy}
                  aria-label={`Disconnect ${gateway.name}`}
                  onClick={() =>
                    void act(async () => {
                      await request(path + '/' + gateway.id, 'DELETE')
                    })
                  }
                >
                  <Unplug />
                  Disconnect
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {list.data?.length === 0 && !canManage && (
        <p className='text-sm text-muted-foreground'>
          No Local Gateways are paired to this account yet.
        </p>
      )}
      {canManage && !pairing && (
        <Button
          disabled={busy}
          onClick={() =>
            void act(async () => {
              const challenge = await request<{ pairing: string }>(
                path,
                'POST',
                {}
              )
              setPairing(challenge.pairing)
              setProof('')
            })
          }
        >
          Get a pairing code
        </Button>
      )}
      {pairing && canManage && (
        <ol className='space-y-4 text-sm'>
          <Step n={1} title='Download the helper'>
            <Button asChild size='sm' variant='outline'>
              <a href='/arcforge-local-pair.mjs' download>
                <Download /> arcforge-local-pair.mjs
              </a>
            </Button>
          </Step>
          <Step n={2} title='Run it as the OpenClaw user'>
            <pre className='overflow-auto rounded-md bg-muted px-3 py-2 font-mono text-xs'>
              {'node arcforge-local-pair.mjs ' +
                account +
                ' ' +
                pairing +
                ' "Gateway name"'}
            </pre>
            <p className='text-xs text-muted-foreground'>
              Code expires in 5 min.{' '}
              <button
                type='button'
                className='underline underline-offset-2'
                disabled={busy}
                onClick={() =>
                  void act(async () => {
                    const challenge = await request<{ pairing: string }>(
                      path,
                      'POST',
                      {}
                    )
                    setPairing(challenge.pairing)
                    setProof('')
                  })
                }
              >
                New code
              </button>
            </p>
          </Step>
          <Step n={3} title='Paste its reply'>
            <Textarea
              aria-label='Pairing response'
              className='font-mono text-xs'
              rows={4}
              value={proof}
              onChange={(event) => setProof(event.target.value)}
            />
            <Button
              disabled={busy || !proof.trim()}
              onClick={() =>
                void act(async () => {
                  let value: unknown
                  try {
                    value = JSON.parse(proof)
                  } catch {
                    throw new Error(
                      'Paste the JSON response printed by the helper.'
                    )
                  }
                  await request(path + '/' + pairing, 'PUT', value)
                  setPairing('')
                  setProof('')
                })
              }
            >
              Confirm pairing
            </Button>
          </Step>
        </ol>
      )}
      {error && (
        <p role='alert' className='text-sm text-destructive'>
          {error}
        </p>
      )}
    </section>
  )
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

// The Agents page opens this from the Create agent menu, so the page shows
// no panel per account (Samuel, 24 Nov 2026: noisy parts go behind buttons).
export function PairGatewayDialog({
  accounts,
  open,
  onOpenChange,
}: {
  accounts: AccountSummary[]
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const sorted = [...accounts].sort(
    (a, b) => Number(b.role === 'owner') - Number(a.role === 'owner')
  )
  const [chosen, setChosen] = useState('')
  const selected = sorted.find((a) => a.id === chosen) ?? sorted[0]
  if (!selected) return null
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className='max-h-[90dvh] overflow-y-auto sm:max-w-xl [&>*]:min-w-0'>
        <DialogHeader>
          <DialogTitle className='flex items-center gap-2'>
            <Cable className='size-5 text-primary' /> Pair a Local Gateway
          </DialogTitle>
          <DialogDescription>
            Your own Linux machine. Arc Forge gets no access to it.
          </DialogDescription>
        </DialogHeader>
        {sorted.length > 1 && (
          <Select value={selected.id} onValueChange={setChosen}>
            <SelectTrigger aria-label='Account' className='w-full'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {sorted.map((a) => (
                <SelectItem key={a.id} value={a.id}>
                  {a.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <LocalGateway
          key={selected.id}
          account={selected.id}
          accountName={selected.name}
          canManage={selected.role === 'owner'}
        />
      </DialogContent>
    </Dialog>
  )
}
