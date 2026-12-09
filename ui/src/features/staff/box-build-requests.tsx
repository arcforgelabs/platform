import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, sendJson } from '@/lib/api'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'

type BuildRequest = {
  id: string
  account: string
  recipient: string
  agent_name: string
  box_id: string | null
  status: keyof typeof statusLabels
}

const statusLabels = {
  awaiting_review: 'Awaiting review',
  building: 'Building',
  needs_attention: 'Needs attention',
  ready: 'Ready',
}

const requestKey = ['box-build-requests']

export function BoxRequestForm({
  onStatus,
}: {
  onStatus: (message: string) => void
}) {
  const client = useQueryClient()
  const [saved, setSaved] = useState<BuildRequest | null>(null)
  const attempt = useRef<{ body: string; id: string } | null>(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  return (
    <form
      className='space-y-4 rounded-xl border bg-card p-4 sm:p-5'
      onSubmit={async (event) => {
        event.preventDefault()
        const input = Object.fromEntries(new FormData(event.currentTarget))
        setPending(true)
        setError('')
        setSaved(null)
        onStatus('')
        const body = JSON.stringify(input)
        if (attempt.current?.body !== body)
          attempt.current = { body, id: crypto.randomUUID() }
        try {
          const result = await sendJson<BuildRequest>(
            'POST',
            '/api/staff/box-build-requests',
            { ...input, id: attempt.current.id }
          )
          setSaved(result)
          onStatus('Request saved')
          attempt.current = null
          void client.invalidateQueries({ queryKey: requestKey })
        } catch (err) {
          onStatus('Check request')
          setError(
            err instanceof Error ? err.message : 'Could not submit request'
          )
        } finally {
          setPending(false)
        }
      }}
    >
      <div className='space-y-1'>
        <h2 className='font-semibold text-strong'>Computer details</h2>
        <p className='text-sm text-muted-foreground'>
          Request a standard computer for an existing account. Deployment and
          spend approval follow separately.
        </p>
      </div>
      <fieldset
        className='grid gap-3 @4xl/content:grid-cols-2'
        disabled={pending}
      >
        {[
          ['account', 'Account ID', 6],
          ['recipient', 'Account owner ID', 36],
          ['agent_name', 'New agent name', 40],
        ].map(([key, label, max]) => (
          <div key={key} className='space-y-1.5'>
            <Label htmlFor={`grant-${key}`}>{label}</Label>
            <Input
              id={`grant-${key}`}
              name={String(key)}
              maxLength={Number(max)}
              required
            />
          </div>
        ))}
        <div className='border-t pt-4 @4xl/content:col-span-2'>
          <Button type='submit' disabled={pending}>
            Submit computer request
          </Button>
        </div>
      </fieldset>
      {error && (
        <p role='alert' className='text-destructive'>
          {error}
        </p>
      )}
      {saved && (
        <p role='status' className='text-sm'>
          Request saved for review. Deployment requires separate approval.
        </p>
      )}
    </form>
  )
}

export function BoxRequestList() {
  const requests = useQuery({
    queryKey: requestKey,
    refetchInterval: 15_000,
    queryFn: () =>
      getJson<{ requests: BuildRequest[] }>('/api/staff/box-build-requests'),
  })

  if (requests.isPending) return <Skeleton className='h-14' />
  const rows = requests.data?.requests

  return (
    <>
      {requests.isError && (
        <p role='alert' className='text-sm text-destructive'>
          {rows
            ? 'Could not refresh computer requests. Showing the last check.'
            : 'Could not load computer requests.'}
        </p>
      )}
      {rows?.length === 0 && (
        <p className='text-sm text-muted-foreground'>
          No computer requests yet.
        </p>
      )}
      {!!rows?.length && (
        <ul className='divide-y text-sm'>
          {rows.map((row) => (
            <li key={row.id} className='space-y-1 py-3 first:pt-0 last:pb-0'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <p className='font-medium text-strong'>{row.agent_name}</p>
                <Badge variant='outline'>{statusLabels[row.status]}</Badge>
              </div>
              <p className='text-muted-foreground'>
                Account <code>{row.account}</code>
                {row.box_id && (
                  <>
                    {' '}
                    · Computer ID <code>{row.box_id}</code>
                  </>
                )}
              </p>
              <details className='text-xs text-muted-foreground'>
                <summary className='w-fit cursor-pointer'>
                  Request details
                </summary>
                <dl className='mt-2 space-y-1 break-all'>
                  <div>
                    <dt className='inline'>Request </dt>
                    <dd className='inline font-mono'>{row.id}</dd>
                  </div>
                  <div>
                    <dt className='inline'>Account owner </dt>
                    <dd className='inline font-mono'>{row.recipient}</dd>
                  </div>
                </dl>
              </details>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
