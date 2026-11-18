import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { demo, getJson, sendJson } from '@/lib/api'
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

type Support = {
  grant: { until: string | null; reason: string; granted_by: string } | null
  job: { state: string } | null
  events: { actor_uid: string; action: string; at: number }[]
}

// No optimistic "access open/closed": a requested grant is not a host receipt.
export function SupportAccess({
  box,
  label,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  box: string
  label: string
  open: boolean
  onOpenChange: (open: boolean) => void
  onCloseAutoFocus: (event: Event) => void
}) {
  const [until, setUntil] = useState('')
  const [reason, setReason] = useState('')
  const path = '/api/claws/' + encodeURIComponent(box) + '/support'
  const query = useQuery({
    queryKey: ['support', path],
    enabled: open,
    queryFn: () =>
      demo
        ? Promise.resolve<Support>({ grant: null, job: null, events: [] })
        : getJson<Support>(path),
    refetchInterval: open && !demo ? 5000 : false,
  })
  const change = useMutation({
    mutationFn: async (end: boolean) => {
      if (demo)
        throw new Error(
          'Support grants need a connected box. Demo changes no access.'
        )
      return sendJson(
        end ? 'DELETE' : 'PUT',
        path,
        end ? undefined : { until: new Date(until).toISOString(), reason }
      )
    },
    onSettled: () => query.refetch(),
  })
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className='max-h-[90dvh] overflow-y-auto'
        onCloseAutoFocus={onCloseAutoFocus}
      >
        <DialogHeader>
          <DialogTitle className='pe-6'>Support access — {label}</DialogTitle>
          <DialogDescription className='text-foreground'>
            Allow Arc Forge support to use SSH on this box. This does not give
            access to the customer app.
          </DialogDescription>
        </DialogHeader>
        <p className='text-sm'>
          Ending or expiry blocks new SSH connections only. Existing sessions
          and multiplexed connections can continue. Contact support if these
          must stop.
        </p>
        {query.isPending ? (
          <p>Loading…</p>
        ) : query.isError ? (
          <p role='alert'>
            Cannot read support access. No access state is confirmed.
          </p>
        ) : (
          <>
            <p>
              Requested end:{' '}
              {query.data.grant?.until
                ? new Date(query.data.grant.until).toLocaleString()
                : 'No grant'}
              . Last job: {query.data.job?.state ?? 'None'}. Host access is not
              independently verified.
            </p>
            <form
              className='grid gap-3'
              onSubmit={(e) => {
                e.preventDefault()
                change.mutate(false)
              }}
            >
              <Label htmlFor={'support-until-' + box}>
                Allow support until (maximum 7 days)
              </Label>
              <Input
                id={'support-until-' + box}
                type='datetime-local'
                required
                value={until}
                onChange={(e) => setUntil(e.target.value)}
              />
              <Label htmlFor={'support-reason-' + box}>
                Reason (no private details)
              </Label>
              <Input
                id={'support-reason-' + box}
                required
                maxLength={200}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <Button disabled={change.isPending}>
                Allow support until this time
              </Button>
            </form>
            <Button
              variant='outline'
              disabled={change.isPending}
              onClick={() => change.mutate(true)}
            >
              End support access now
            </Button>
            {change.isSuccess && (
              <p role='status'>
                Request saved. The short job must run before new connections
                change.
              </p>
            )}
            {change.isError && (
              <p role='alert'>
                {change.error.message} Read the state again before retrying.
              </p>
            )}
            <h3>Last 10 grant and end requests</h3>
            <ul className='space-y-2 text-sm'>
              {query.data.events.map((e, i) => (
                <li key={i}>
                  {new Date(e.at).toLocaleString()} — {e.action} — {e.actor_uid}
                </li>
              ))}
            </ul>
            <p className='text-sm'>
              SSH sessions are recorded in the box journal. The security agent
              forwards them to Wazuh when deployed. Session history is not yet
              shown here.
            </p>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
