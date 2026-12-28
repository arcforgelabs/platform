import { useEffect, useState } from 'react'
import { Check, Copy, Server, X, ExternalLink } from 'lucide-react'
import { agentNotice } from '@/lib/agent-status'
import { type Claw } from '@/lib/api'
import { useBackups } from '@/lib/console-api'
import { since } from '@/lib/format'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from '@/components/ui/dialog'
import { AgentAvatar } from '@/components/agent-avatar'
import { AgentKind, AgentStatus, CopyAgentUrl } from './agent-card-metadata'
import { states, archiveLabel } from './agent-labels'
import { BackupStatus, StatusIcon } from './claw-card'
import type { Agent } from './index'

function CopyErrorDetails({ lastSeen }: { lastSeen: number | null }) {
  const [result, setResult] = useState<'copied' | 'failed'>()
  useEffect(() => {
    if (result !== 'copied') return
    const timer = window.setTimeout(() => setResult(undefined), 1500)
    return () => window.clearTimeout(timer)
  }, [result])
  // Only include known diagnostic fields. The gateway record can contain keys.
  const details = [
    'Arc Forge Console — Local agent — Remote unavailable',
    'Remote access is on, but the Console can’t reach this agent. Check that its computer is online and OpenClaw is running.',
    lastSeen == null
      ? 'No check-in recorded.'
      : 'Last check-in (UTC) ' + new Date(lastSeen).toISOString(),
  ].join('\n')

  async function copy() {
    try {
      await navigator.clipboard.writeText(details)
      setResult('copied')
    } catch {
      setResult('failed')
    }
  }

  return (
    <>
      <div className='flex items-center gap-2'>
        <AgentStatus {...states.unavailable} />
        {states.unavailable.label}
        <Button
          type='button'
          size='icon'
          variant='ghost'
          className='ms-auto size-8 shrink-0 text-muted-foreground any-pointer-coarse:size-11'
          title='Copy error details'
          aria-label='Copy error details'
          onClick={copy}
        >
          {result === 'copied' ? <Check className='text-ok' /> : <Copy />}
        </Button>
      </div>
      <span role='status' className='sr-only'>
        {result === 'copied' && 'Error details copied'}
        {result === 'failed' && 'Copy failed. Select the error details below.'}
      </span>
      {result === 'failed' && (
        <div className='ps-10 pb-2 text-sm text-muted-foreground'>
          <p>Copy the details below by hand.</p>
          <textarea
            readOnly
            aria-label='Error details'
            className='mt-1 w-full rounded-md border p-2 text-xs'
            rows={6}
            value={details}
            onFocus={(event) => event.currentTarget.select()}
          />
        </div>
      )}
    </>
  )
}

function CloudDetails({ claw }: { claw: Claw }) {
  const backups = useBackups()
  const backup = backups.data?.find((item) => item.claw === claw.name)
  const last = backup?.points.reduce(
    (latest, p) => (p.at > latest ? p.at : latest),
    ''
  )
  const status =
    claw.archive && claw.archive !== 'available'
      ? archiveLabel[claw.archive]
      : agentNotice(claw) || claw.status || 'Unknown'
  const checks = claw.checks ?? []
  return (
    <>
      <div className='space-y-1 py-4'>
        <div className='flex items-center gap-2 capitalize'>
          <StatusIcon claw={claw} />
          {status}
        </div>
        <div className='flex items-center gap-2'>
          <AgentKind />
          Cloud agent
        </div>
        {claw.version && (
          <p className='ps-10 text-xs wrap-anywhere text-muted-foreground'>
            OpenClaw {claw.version}
          </p>
        )}
        <CopyAgentUrl
          key={claw.url}
          url={claw.url}
          label={claw.label}
          showHost
        />
      </div>
      {checks.length > 1 && (
        <div className='space-y-3 py-4'>
          <div className='flex justify-between text-xs text-muted-foreground'>
            <span>Recent checks</span>
            <span>{since(checks[checks.length - 1].at)}</span>
          </div>
          <div className='flex gap-1'>
            {checks.map((check, i) => (
              <span
                key={i}
                title={check.at + ' ' + check.state}
                className={
                  'h-4 max-w-5 flex-1 rounded-sm ' +
                  (check.state === 'ok'
                    ? 'bg-ok'
                    : check.state === 'down'
                      ? 'bg-destructive'
                      : 'bg-muted-foreground/40')
                }
              >
                <span className='sr-only'>{check.state}</span>
              </span>
            ))}
          </div>
        </div>
      )}
      <div className='py-4'>
        <h3 className='mb-2 text-xs text-muted-foreground'>Backups</h3>
        <div className='flex items-center gap-2'>
          <BackupStatus backup={backup} pending={backups.isPending} />
          {backups.isPending
            ? 'Loading...'
            : !backup
              ? 'Unavailable'
              : backup.state === 'off'
                ? 'Schedule off'
                : 'Scheduled'}
        </div>
        {backup && (
          <p className='ps-10 text-xs text-muted-foreground'>
            {last ? 'Last backup ' + since(last) : 'No backup yet'}
          </p>
        )}
      </div>
      {(!claw.archive || claw.archive === 'available') && (
        <div className='pt-4'>
          <Button variant='secondary' className='w-full' asChild>
            <a href={claw.url} target='_blank' rel='noopener noreferrer'>
              Open agent <ExternalLink />
            </a>
          </Button>
        </div>
      )}
    </>
  )
}

export function AgentDetails({
  agent,
  compact,
  close,
}: {
  agent: Agent
  compact: boolean
  close: () => void
}) {
  const name = agent.kind === 'native' ? agent.claw.label : agent.gateway.name
  const body = (
    <div className='divide-y text-sm'>
      <div className='flex items-center gap-3 pb-4'>
        {agent.kind === 'native' ? (
          <AgentAvatar
            claw={agent.claw}
            className='size-12 shrink-0 rounded-xl bg-muted object-contain p-1'
          />
        ) : (
          <Server className='size-8' />
        )}
        <h2 className='min-w-0 flex-1 text-lg font-semibold wrap-anywhere'>
          {name}
        </h2>
        {!compact && (
          <Button
            variant='ghost'
            size='icon'
            aria-label='Close details'
            onClick={close}
          >
            <X />
          </Button>
        )}
      </div>
      {agent.kind === 'native' ? (
        <CloudDetails claw={agent.claw} />
      ) : (
        <div className='space-y-1 py-4'>
          {agent.status === 'unavailable' ? (
            <CopyErrorDetails
              key={agent.id}
              lastSeen={agent.gateway.remote?.lastSeen ?? null}
            />
          ) : (
            <div className='flex items-center gap-2'>
              <AgentStatus {...states[agent.status]} />
              {states[agent.status].label}
            </div>
          )}
          <div className='flex items-center gap-2'>
            <AgentKind local />
            Local agent
          </div>
          <p className='ps-10 text-xs text-muted-foreground'>
            {agent.gateway.accountName}
          </p>
          {agent.gateway.remote?.lastSeen != null && (
            <p className='ps-10 text-xs text-muted-foreground'>
              Last seen{' '}
              {since(new Date(agent.gateway.remote.lastSeen).toISOString())}
            </p>
          )}
        </div>
      )}
    </div>
  )
  return compact ? (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) close()
      }}
    >
      <DialogContent className='max-h-[90dvh] overflow-y-auto'>
        <DialogTitle className='sr-only'>Agent details</DialogTitle>
        <DialogDescription className='sr-only'>{name}</DialogDescription>
        {body}
      </DialogContent>
    </Dialog>
  ) : (
    <aside
      aria-label='Agent details'
      className='sticky top-4 max-h-[calc(100dvh-6rem)] w-[clamp(16rem,22vw,20rem)] shrink-0 overflow-y-auto rounded-2xl border bg-card p-4 motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-right-2'
    >
      {body}
    </aside>
  )
}
