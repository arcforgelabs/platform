import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getJson } from '@/lib/api'
import { sendHigh, STEP_UP_NEEDED, stepUpHref } from '@/lib/staff-api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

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

export function BoxBuildRequests() {
  const [saved, setSaved] = useState<BuildRequest | null>(null)
  const attempt = useRef<{ body: string; id: string } | null>(null)
  const requests = useQuery({
    queryKey: ['box-build-requests'],
    refetchInterval: 15_000,
    queryFn: () =>
      getJson<{ requests: BuildRequest[] }>('/api/staff/box-build-requests'),
  })
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  return (
    <form
      className='max-w-xl space-y-4 rounded-lg border p-5'
      onSubmit={async (event) => {
        event.preventDefault()
        const input = Object.fromEntries(new FormData(event.currentTarget))
        setPending(true)
        setError('')
        setSaved(null)
        const body = JSON.stringify(input)
        if (attempt.current?.body !== body)
          attempt.current = { body, id: crypto.randomUUID() }
        try {
          const result = await sendHigh<BuildRequest>(
            'POST',
            '/api/staff/high/box-build-requests',
            { ...input, id: attempt.current.id }
          )
          setSaved(result)
          attempt.current = null
          void requests.refetch()
        } catch (err) {
          setError(
            err instanceof Error ? err.message : 'Could not submit request'
          )
        } finally {
          setPending(false)
        }
      }}
    >
      <h2 className='font-semibold'>Provision without Stripe</h2>
      <p className='text-sm text-muted-foreground'>
        Request a standard box for an existing account. Deployment and spend
        approval are separate.
      </p>
      <fieldset className='space-y-3' disabled={pending}>
        {[
          ['account', 'Account ID', 6],
          ['recipient', 'Account owner ID', 36],
          ['agent_name', 'New agent name', 40],
        ].map(([key, label, max]) => (
          <div key={key} className='space-y-1'>
            <Label htmlFor={`grant-${key}`}>{label}</Label>
            <Input
              id={`grant-${key}`}
              name={String(key)}
              maxLength={Number(max)}
              required
            />
          </div>
        ))}
        <Button type='submit' disabled={pending}>
          Submit box request
        </Button>
      </fieldset>
      {error === STEP_UP_NEEDED ? (
        <p role='alert' className='text-sm'>
          <a
            className='underline'
            href={stepUpHref('/staff')}
            target='_blank'
            rel='noopener'
          >
            Confirm with your YubiKey
          </a>{' '}
          and submit the form again.
        </p>
      ) : (
        error && (
          <p role='alert' className='text-destructive'>
            {error}
          </p>
        )
      )}
      {saved && (
        <p role='status' className='text-sm'>
          Request saved for review. No box was queued.
        </p>
      )}
      <h3 className='font-medium'>Recent box requests</h3>
      {requests.isError && (
        <p role='alert' className='text-destructive'>
          Could not load box requests.
        </p>
      )}
      <ul className='space-y-2 text-sm'>
        {requests.data?.requests?.map((row) => (
          <li key={row.id}>
            {row.agent_name} ({row.account}) — {statusLabels[row.status]}
            {row.box_id && (
              <>
                {' '}
                · Box: <code>{row.box_id}</code>
              </>
            )}
            <br />
            Request: <code>{row.id}</code>
            <br />
            Account owner: <code>{row.recipient}</code>
          </li>
        ))}
      </ul>
    </form>
  )
}
