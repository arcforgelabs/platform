import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Server } from 'lucide-react'
import { ago } from '@/lib/format'
import {
  localGatewayRequest,
  localGatewaysPath,
  localGatewaysQuery,
  type SelfHostedGateway,
} from '@/lib/local-gateways-api'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'

const stateLabels = {
  disabled: 'Paired',
  paused: 'Remote access paused',
  unavailable: 'Remote unavailable',
  ready: 'Ready',
} as const

export function SelfHostedCard({
  gateway,
  row = false,
}: {
  gateway: SelfHostedGateway
  row?: boolean
}) {
  const { account, name, id, remote } = gateway
  const path = `${localGatewaysPath(account)}/${encodeURIComponent(id)}`
  const client = useQueryClient()
  const [now, setNow] = useState(Date.now)
  const readyUntil = remote?.readyUntil ?? 0
  useEffect(() => {
    if (!readyUntil) return
    const refreshClock = () => setNow(Date.now())
    const timer = window.setTimeout(
      refreshClock,
      Math.max(0, readyUntil - Date.now())
    )
    document.addEventListener('visibilitychange', refreshClock)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', refreshClock)
    }
  }, [readyUntil])
  const status =
    remote?.status === 'ready' && now >= readyUntil
      ? 'unavailable'
      : (remote?.status ?? 'disabled')
  const canOpen = status === 'ready' && remote?.canOpen
  const change = useMutation({
    mutationFn: (settings: { enabled: boolean; revision: number }) =>
      localGatewayRequest(`${path}/remote`, 'PUT', settings),
    onSettled: () =>
      client.invalidateQueries({
        queryKey: localGatewaysQuery(account).queryKey,
      }),
  })
  return (
    <Card className={cn('gap-0 overflow-hidden py-0', row && 'sm:flex-row')}>
      <div
        className={cn(
          'grid h-36 shrink-0 place-items-center bg-primary/5 text-primary/70',
          row && 'h-28 sm:w-40'
        )}
      >
        <Server aria-hidden className='size-8' />
      </div>
      <div className='flex min-w-0 flex-1 flex-col gap-3 p-4'>
        <div>
          <h3 className='text-xl font-semibold wrap-break-word'>{name}</h3>
          <p className='mt-1 truncate text-xs text-muted-foreground'>
            {gateway.accountName}
          </p>
        </div>
        <div className='flex flex-wrap items-center gap-2'>
          <Badge variant='outline'>Self-hosted</Badge>
          <span className='text-xs text-muted-foreground'>
            {stateLabels[status]}
          </span>
        </div>
        {remote?.lastSeen != null && (
          <p className='text-xs text-muted-foreground'>
            Last seen {ago(new Date(remote.lastSeen).toISOString())} ago
          </p>
        )}
        {remote && (canOpen || remote.canManage) && (
          <div className='flex flex-wrap gap-2'>
            {canOpen && (
              <Button asChild size='sm' variant='outline'>
                <a href={`${path}/open`} target='_blank' rel='noopener'>
                  <ExternalLink /> Open in browser
                </a>
              </Button>
            )}
            {remote.canManage && (
              <Button
                size='sm'
                variant='outline'
                disabled={change.isPending}
                onClick={() =>
                  change.mutate({
                    enabled: !remote.enabled,
                    revision: remote.revision,
                  })
                }
              >
                {remote.enabled
                  ? 'Pause remote access'
                  : 'Enable remote access'}
              </Button>
            )}
          </div>
        )}
        {change.error && (
          <p role='alert' className='text-sm text-destructive'>
            {change.error.message}
          </p>
        )}
      </div>
    </Card>
  )
}
