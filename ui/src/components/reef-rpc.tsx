import { useEffect, useState } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { demo, getJson, sendJson } from '@/lib/api'
import { Button } from '@/components/ui/button'

type Status = {
  version: string | null
  until: number | null
  job: {
    state: keyof typeof labels
    checkedAt: number | null
  } | null
}
const labels = {
  waiting: 'Checking channels…',
  connected: 'Channels connected',
  disconnected: 'Channels disconnected',
  expired: 'Check timed out',
  unknown: 'No connection details available',
  none_enabled: 'No enabled channels are set up',
  mixed: 'Some channels are connected and others are disconnected',
  unreported: 'OpenClaw did not report a connection for every channel',
  invalid_reply: 'OpenClaw returned an unreadable answer',
  call_failed: 'The local OpenClaw call failed',
  call_timeout: 'OpenClaw took too long to reply',
  setup_failed: 'The channel checker could not start',
}
export function ReefRpc({ staff = false }: { staff?: boolean }) {
  const path = staff
    ? '/api/staff/reef-diagnostics'
    : '/api/claws/cw42km/diagnostics'
  const query = useQuery({
    queryKey: ['reef-rpc', path],
    enabled: !demo,
    retry: false,
    gcTime: 0,
    queryFn: () => getJson<Status>(path),
    refetchInterval: (q) =>
      q.state.data?.job?.state === 'waiting'
        ? 3000
        : q.state.data && (staff || q.state.data.until)
          ? 15000
          : false,
  })
  const data = query.data
  const [ended, setEnded] = useState<string | null>(null)
  useEffect(() => {
    if (!data?.until) return
    const timer = setTimeout(
      () => setEnded(data.version),
      Math.max(0, data.until - Date.now())
    )
    return () => clearTimeout(timer)
  }, [data?.until, data?.version])
  const active = !!data?.until && data.version !== ended
  const action = useMutation({
    mutationFn: () =>
      sendJson(staff ? 'POST' : active ? 'DELETE' : 'PUT', path, {
        version: data?.version,
      }),
    onSettled: async () => {
      await query.refetch()
    },
  })
  if (query.isError && data && !demo)
    return (
      <p role='alert'>
        Cannot check access.{' '}
        <button type='button' onClick={() => void query.refetch()}>
          Try again
        </button>
      </p>
    )
  if (!data || query.isError || demo) return null
  const job = active ? data.job : null
  return (
    <div className='grid w-full gap-2 rounded-lg border p-3 text-sm'>
      <p className='font-medium'>Channel diagnostics</p>
      <p className='text-muted-foreground'>
        {active && data.until
          ? 'Allowed until ' + new Date(data.until).toLocaleTimeString()
          : staff
            ? 'Waiting for customer permission.'
            : 'Let support see if channels are connected for 15 minutes. This does not share messages or grant SSH access.'}
      </p>
      {staff && job && (
        <p role='status'>
          {labels[job.state]}
          {job.checkedAt
            ? ' · ' + new Date(job.checkedAt).toLocaleTimeString()
            : ''}
        </p>
      )}
      {(!staff || active) && (
        <Button
          className='justify-self-start'
          type='button'
          size='sm'
          variant='outline'
          disabled={action.isPending || job?.state === 'waiting'}
          onClick={() => action.mutate()}
        >
          {staff
            ? 'Check channels'
            : active
              ? 'End diagnostics'
              : 'Allow for 15 minutes'}
        </Button>
      )}
      {action.isError && (
        <p role='alert'>
          Could not confirm the change. Check the current status before trying
          again.
        </p>
      )}
    </div>
  )
}
