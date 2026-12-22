import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Server } from 'lucide-react'
import { since } from '@/lib/format'
import {
  localGatewayRequest,
  localGatewaysPath,
  localGatewaysQuery,
  type SelfHostedGateway,
} from '@/lib/local-gateways-api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { AgentKind, AgentStatus } from './agent-card-metadata'

const states = {
  disabled: { label: 'Paired', state: 'off' },
  paused: { label: 'Remote access paused', state: 'paused' },
  unavailable: { label: 'Remote unavailable', state: 'down' },
  ready: { label: 'Ready', state: 'ok' },
} as const

export function SelfHostedCard({
  gateway,
  status,
  row = false,
}: {
  gateway: SelfHostedGateway
  status: keyof typeof states
  row?: boolean
}) {
  const { account, name, id, remote } = gateway
  const path = `${localGatewaysPath(account)}/${encodeURIComponent(id)}`
  const client = useQueryClient()
  const canOpen = status === 'ready' && remote?.canOpen
  const lastSeen =
    remote?.lastSeen != null
      ? `Last seen ${since(new Date(remote.lastSeen).toISOString())}`
      : undefined
  const change = useMutation({
    mutationFn: (settings: { enabled: boolean; revision: number }) =>
      localGatewayRequest(`${path}/remote`, 'PUT', settings),
    onSettled: () =>
      client.invalidateQueries({
        queryKey: localGatewaysQuery(account).queryKey,
      }),
  })
  return (
    <Card className={cn('gap-0 overflow-hidden py-0', row && 'flex-row')}>
      <div
        className={cn(
          'grid h-36 shrink-0 place-items-center bg-primary/5 text-primary/70',
          row && 'h-auto min-h-28 w-20 min-[480px]:w-28 sm:w-40'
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
        <div className='flex flex-wrap items-center gap-1'>
          <AgentStatus {...states[status]} detail={lastSeen} />
          <AgentKind local />
        </div>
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
