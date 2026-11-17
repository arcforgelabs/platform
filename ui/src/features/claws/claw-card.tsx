import { Link } from '@tanstack/react-router'
import { ArchiveRestore, Ellipsis } from 'lucide-react'
import { type Claw } from '@/lib/api'
import { useBackups } from '@/lib/console-api'
import { ago } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { OpenClawMark } from '@/components/openclaw-mark'
import { PixelIcon } from '@/components/pixel-icon'

// DRAFT ONLY: ?card=1|2|3 picks a layout for Samuel to compare. The chosen
// layout stays and this switch goes before the pull request.
export type CardLayout = 'tile' | 'row' | 'poster' | 'now'
export function cardLayout(): CardLayout {
  const v =
    typeof window === 'undefined'
      ? null
      : new URLSearchParams(window.location.search).get('card')
  return v === '1' ? 'tile' : v === '2' ? 'row' : v === '3' ? 'poster' : 'now'
}

export function ClawCard({ claw }: { claw: Claw }) {
  const layout = cardLayout()
  if (layout === 'tile') return <TileCard claw={claw} />
  if (layout === 'row') return <RowCard claw={claw} />
  if (layout === 'poster') return <PosterCard claw={claw} />
  return <NowCard claw={claw} />
}

// The last backup of this agent, as "2 h", or undefined.
function useLastBackup(name: string) {
  const { data } = useBackups()
  const times = data
    ?.find((b) => b.claw === name)
    ?.points.map((p) => p.at)
    .sort()
  const last = times?.[times.length - 1]
  return last ? ago(last) : undefined
}

function StatusStrip({ claw }: { claw: Claw }) {
  if (!claw.status) return null
  const online = claw.status === 'online'
  return (
    <div
      aria-hidden
      className={cn(
        'h-[3px] opacity-80',
        online
          ? 'bg-[repeating-linear-gradient(90deg,var(--color-ok)_0_6px,transparent_6px_8px)]'
          : 'bg-[repeating-linear-gradient(90deg,var(--color-warn)_0_6px,transparent_6px_8px)]'
      )}
    />
  )
}

function StatusText({ claw }: { claw: Claw }) {
  if (!claw.status) return null
  const online = claw.status === 'online'
  return (
    <span className='flex items-center gap-1.5 text-sm text-muted-foreground capitalize'>
      <span
        aria-hidden
        className={cn('size-1.5 rounded-full', online ? 'bg-ok' : 'bg-warn')}
      />
      {claw.status}
    </span>
  )
}

// Layout 1, Tile: as the Home tiles. A big pixel icon, the name, the status
// in words, and a foot row with the last backup and the actions.
function TileCard({ claw }: { claw: Claw }) {
  const last = useLastBackup(claw.name)
  return (
    <Card className='gap-0 overflow-hidden py-0'>
      <div className='flex items-start gap-5 p-6'>
        <PixelIcon name={claw.name} className='size-16 shrink-0 text-strong' />
        <div className='min-w-0 flex-1'>
          <h3 className='truncate text-xl leading-tight font-normal text-strong'>
            {claw.label}
          </h3>
          <p className='mt-1 truncate font-mono text-xs text-muted-foreground'>
            {new URL(claw.url).host}
          </p>
          <div className='mt-3 flex flex-wrap items-center gap-x-4 gap-y-1'>
            <StatusText claw={claw} />
            {claw.version && (
              <span className='font-mono text-xs text-muted-foreground'>
                v{claw.version}
              </span>
            )}
          </div>
        </div>
      </div>
      <div className='flex items-center gap-2 border-t px-6 py-3'>
        <span className='text-xs text-muted-foreground'>
          {last ? `Last backup ${last} ago` : 'No backup yet'}
        </span>
        <span className='ms-auto flex items-center gap-1'>
          <ClawActions claw={claw} grow={false} />
        </span>
      </div>
    </Card>
  )
}

// Layout 2, Row: one wide row for each agent, as Blacksmith's Run History.
// Everything on one line; the list grows down, not across.
function RowCard({ claw }: { claw: Claw }) {
  const last = useLastBackup(claw.name)
  return (
    <Card className='gap-0 overflow-hidden py-0'>
      <div className='flex flex-wrap items-center gap-x-5 gap-y-3 px-5 py-4'>
        <div className='flex size-11 shrink-0 items-center justify-center rounded-lg border bg-background text-strong'>
          <PixelIcon name={claw.name} className='size-8' />
        </div>
        <div className='min-w-0 flex-1 basis-48'>
          <h3 className='truncate text-base leading-tight text-strong'>
            {claw.label}
          </h3>
          <p className='mt-0.5 truncate font-mono text-xs text-muted-foreground'>
            {new URL(claw.url).host}
          </p>
        </div>
        <div className='flex items-center gap-5 max-sm:w-full'>
          <StatusText claw={claw} />
          <span className='hidden font-mono text-xs text-muted-foreground md:inline'>
            {claw.version && `v${claw.version}`}
          </span>
          <span className='hidden text-xs text-muted-foreground lg:inline'>
            {last ? `Backup ${last} ago` : 'No backup yet'}
          </span>
          <span className='ms-auto flex items-center gap-1'>
            <ClawActions claw={claw} grow={false} />
          </span>
        </div>
      </div>
      <StatusStrip claw={claw} />
    </Card>
  )
}

// Layout 3, Poster: a tall card. The pixel icon sits large on an accent band
// at the top, as Blacksmith's coming-soon heroes; the name and Open below.
function PosterCard({ claw }: { claw: Claw }) {
  const last = useLastBackup(claw.name)
  return (
    <Card className='gap-0 overflow-hidden py-0'>
      <div className='relative flex h-36 items-center justify-center bg-primary/10 text-primary'>
        <PixelIcon name={claw.name} className='size-24' />
        <span className='absolute end-4 top-4'>
          <ClawStatus claw={claw} />
        </span>
      </div>
      <StatusStrip claw={claw} />
      <div className='p-5'>
        <h3 className='truncate text-xl leading-tight font-normal text-strong'>
          {claw.label}
        </h3>
        <p className='mt-1 truncate font-mono text-xs text-muted-foreground'>
          {new URL(claw.url).host}
          {claw.version && ` · v${claw.version}`}
        </p>
        <p className='mt-1 text-xs text-muted-foreground'>
          {last ? `Last backup ${last} ago` : 'No backup yet'}
        </p>
        <div className='mt-4 flex items-center gap-2'>
          <ClawActions claw={claw} />
        </div>
      </div>
    </Card>
  )
}

// Now: the draft B card.
function NowCard({ claw }: { claw: Claw }) {
  return (
    <Card className='gap-0 overflow-hidden py-0'>
      <div className='flex items-start gap-4 p-5 pb-4'>
        <div className='flex size-12 shrink-0 items-center justify-center rounded-lg border bg-background text-strong'>
          <PixelIcon name={claw.name} className='size-9' />
        </div>
        <div className='min-w-0 flex-1'>
          <div className='flex items-start gap-2'>
            <h3 className='truncate text-lg leading-tight font-normal text-strong'>
              {claw.label}
            </h3>
            <ClawStatus claw={claw} />
          </div>
          <div className='mt-2 flex flex-wrap gap-1.5'>
            <Chip>{new URL(claw.url).host}</Chip>
            {claw.version && <Chip>v{claw.version}</Chip>}
          </div>
        </div>
      </div>
      <div className='flex gap-2 px-5 pb-4'>
        <ClawActions claw={claw} />
      </div>
      <StatusStrip claw={claw} />
    </Card>
  )
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className='max-w-full truncate rounded-[5px] border px-1.5 py-px font-mono text-[11px] text-muted-foreground'>
      {children}
    </span>
  )
}

// A small tag, as Blacksmith's "Peak" and "Coming soon" tags.
export function ClawStatus({ claw }: { claw: Claw }) {
  if (!claw.status) return null
  const online = claw.status === 'online'
  return (
    <span
      className='ms-auto flex shrink-0 items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs text-strong capitalize'
      title={claw.version ? `Version ${claw.version}` : undefined}
    >
      <span
        aria-hidden
        className={cn('size-1.5 rounded-full', online ? 'bg-ok' : 'bg-warn')}
      />
      {claw.status}
    </span>
  )
}

// Open is the one action on the card, with the OpenClaw lobster. View backups
// (Export lives there) and later actions sit in the "more" menu, so they do not compete with Open.
export function ClawActions({
  claw,
  grow = true,
}: {
  claw: Claw
  grow?: boolean
}) {
  return (
    <>
      {/* As the Home card's Open: a dark pill with the accent lobster and
          accent text. */}
      <Button
        asChild
        className={cn(
          'rounded-full border border-primary/25 bg-background px-5 text-primary hover:bg-primary/10',
          grow && 'min-w-32'
        )}
      >
        <a href={claw.url} target='_blank' rel='noopener noreferrer'>
          <OpenClawMark className='size-4' /> Open
        </a>
      </Button>
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <Button
            variant='ghost'
            size='icon'
            className={cn('rounded-full', grow && 'ms-auto')}
            aria-label={`More for ${claw.label}`}
          >
            <Ellipsis />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align='end'>
          <DropdownMenuItem asChild>
            <Link to='/backups' search={{ agent: claw.name }}>
              <ArchiveRestore /> View backups
            </Link>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </>
  )
}
