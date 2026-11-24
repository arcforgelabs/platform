import { Link } from '@tanstack/react-router'
import {
  ArrowRight,
  LifeBuoy,
  MessagesSquare,
  Plus,
  UserPlus,
} from 'lucide-react'
import { type Claw, demo, useMe, useClaws } from '@/lib/api'
import { useUsage } from '@/lib/console-api'
import { money } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { MascotPreview } from '@/components/mascot-preview'
import { MASCOTS, mascotOf } from '@/components/mascots'
import { ClawStatus } from '@/features/claws/claw-card'

// Home, as the Blacksmith home (Samuel, 24 Nov 2026): one narrow column in
// the middle of the window, a greeting, two big cards side by side (the
// main agent on the accent tint, and Support), then wide rows. Each big
// card has one main button and one quieter link under a line.
export function Home() {
  const { data: me } = useMe()
  const first = (me?.name ?? '').split(' ')[0]
  return (
    <>
      <Header title='Home' />
      <Main>
        <div className='mx-auto flex min-h-[calc(100svh-6rem)] max-w-3xl flex-col justify-center gap-4 py-6'>
          <div className='flex items-center gap-2'>
            <h1 className='text-2xl font-normal tracking-tight text-strong'>
              {greeting()}
              {first && `, ${first}`}
            </h1>
            {demo && <Badge variant='outline'>Demo data</Badge>}
          </div>
          <div className='grid gap-4 md:grid-cols-2'>
            <AgentTile />
            <SupportTile />
          </div>
          <UsageRow />
          <ActivityRow />
        </div>
      </Main>
    </>
  )
}

function greeting(hour = new Date().getHours()) {
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
}

// A big card: a picture at the top right, the name, one main button, a line,
// then one quieter link.
function Tile({
  className,
  picture,
  title,
  tag,
  action,
  foot,
}: {
  className?: string
  picture: React.ReactNode
  title: string
  tag?: React.ReactNode
  action: React.ReactNode
  foot: React.ReactNode
}) {
  return (
    <div
      className={cn(
        'flex min-h-72 flex-col rounded-xl border p-5',
        className ?? 'bg-card'
      )}
    >
      <div className='flex flex-1 items-end justify-between gap-4'>
        <div className='grid min-w-0 gap-3 pb-1'>
          <div className='flex min-w-0 items-center gap-2'>
            <h2 className='truncate text-xl font-normal text-strong'>
              {title}
            </h2>
            {tag}
          </div>
          <div>{action}</div>
        </div>
        <div className='self-start'>{picture}</div>
      </div>
      <div className='mt-5 border-t pt-4'>{foot}</div>
    </div>
  )
}

const pill =
  'inline-flex h-8 items-center gap-1.5 rounded-full px-3.5 text-sm font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'

function FootLink({
  to,
  icon: Icon,
  title,
  text,
}: {
  to: '/team' | '/usage' | '/support' | '/create-agent'
  icon: React.ElementType
  title: string
  text: string
}) {
  return (
    <Link
      to={to}
      className='group flex items-center gap-3 rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'
    >
      <Icon className='size-7 shrink-0 stroke-1 text-muted-foreground' />
      <span className='min-w-0 flex-1'>
        <span className='block text-sm font-medium text-strong'>{title}</span>
        <span className='block text-sm text-muted-foreground'>{text}</span>
      </span>
      <ArrowRight className='size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5' />
    </Link>
  )
}

// The main agent: the first that is online. The accent tint sits over the
// card, and the mascot has no fill of its own (the platform mascot rule).
function AgentTile() {
  const { data: claws } = useClaws()
  const claw: Claw | undefined =
    claws?.find((c) => c.status === 'online') ?? claws?.[0]
  const foot = (
    <FootLink
      to='/team'
      icon={UserPlus}
      title='Invite your team'
      text='Every member can use every agent.'
    />
  )
  if (!claw)
    return (
      <Tile
        className='bg-[color-mix(in_srgb,var(--primary)_10%,var(--card))]'
        picture={
          <span className='text-primary/40'>
            <MascotPreview rows={MASCOTS[mascotOf({ name: 'new' })]} cell={7} />
          </span>
        }
        title='No agent yet'
        action={
          <Link
            to='/create-agent'
            className={cn(pill, 'bg-primary text-primary-foreground')}
          >
            <Plus className='size-4' /> Create agent
          </Link>
        }
        foot={foot}
      />
    )
  return (
    <Tile
      className='bg-[color-mix(in_srgb,var(--primary)_10%,var(--card))]'
      picture={
        <span className='text-primary'>
          <MascotPreview rows={MASCOTS[mascotOf(claw)]} cell={7} />
        </span>
      }
      title={claw.label}
      tag={<ClawStatus claw={claw} />}
      action={
        <a
          href={claw.url}
          target='_blank'
          rel='noopener noreferrer'
          className={cn(pill, 'bg-primary text-primary-foreground')}
        >
          Open agent
        </a>
      }
      foot={foot}
    />
  )
}

function SupportTile() {
  return (
    <Tile
      picture={
        <LifeBuoy className='size-24 stroke-[0.75] text-muted-foreground/60' />
      }
      title='Support'
      action={
        <Link to='/support' className={cn(pill, 'bg-strong text-background')}>
          Contact support
        </Link>
      }
      foot={
        <FootLink
          to='/support'
          icon={MessagesSquare}
          title='See your requests'
          text='Arc Forge answers each request here.'
        />
      }
    />
  )
}

// A wide row: an icon, a name with an optional tag, a line of text, a
// picture on the right, and an arrow when it opens a page.
function WideRow({
  to,
  icon,
  title,
  tag,
  text,
  picture,
}: {
  to?: '/usage'
  icon: React.ReactNode
  title: string
  tag?: React.ReactNode
  text: string
  picture: React.ReactNode
}) {
  const body = (
    <>
      <span className='shrink-0'>{icon}</span>
      <span className='min-w-0 flex-1'>
        <span className='flex items-center gap-2'>
          <span className='text-xl font-normal text-strong'>{title}</span>
          {tag}
        </span>
        <span className='block text-sm text-muted-foreground'>{text}</span>
      </span>
      <span className='shrink-0 max-sm:hidden'>{picture}</span>
      <ArrowRight
        className={cn(
          'size-4 shrink-0 text-muted-foreground',
          !to && 'invisible'
        )}
      />
    </>
  )
  const box =
    'flex items-center gap-5 rounded-xl border bg-card px-5 py-5 outline-none'
  return to ? (
    <Link
      to={to}
      className={cn(
        box,
        'transition-colors hover:bg-accent/40 focus-visible:ring-[3px] focus-visible:ring-ring/50'
      )}
    >
      {body}
    </Link>
  ) : (
    <div className={box}>{body}</div>
  )
}

// A strip of squares, filled up to a share (0 to 1), as Blacksmith's
// Sandboxes picture.
function Squares({
  share,
  cols = 22,
  soon = false,
}: {
  share: number
  cols?: number
  soon?: boolean
}) {
  const total = cols * 4
  const on = Math.round(Math.min(1, Math.max(0, share)) * total)
  return (
    <span
      aria-hidden
      className='grid gap-[3px]'
      style={{ gridTemplateColumns: `repeat(${cols}, 6px)` }}
    >
      {Array.from({ length: total }, (_, i) => {
        const col = i % cols
        const lit = col < Math.round((on / total) * cols)
        return (
          <span
            key={i}
            className={cn(
              'size-1.5 rounded-[1px]',
              lit
                ? soon
                  ? 'bg-muted-foreground/60'
                  : 'bg-primary'
                : 'bg-muted-foreground/25'
            )}
          />
        )
      })}
    </span>
  )
}

function PixelIcon({ rows }: { rows: string[] }) {
  return (
    <span aria-hidden className='grid grid-cols-4 gap-1'>
      {rows
        .join('')
        .split('')
        .map((c, i) => (
          <span
            key={i}
            className={cn(
              'size-3 rounded-[2px]',
              c === '#' ? 'bg-strong' : 'bg-muted-foreground/40'
            )}
          />
        ))}
    </span>
  )
}

function UsageRow() {
  const { data: usage } = useUsage()
  const share = usage ? usage.included.used / (usage.included.limit || 1) : 0
  return (
    <WideRow
      to='/usage'
      icon={<PixelIcon rows={['#...', '#.#.', '#.##', '####']} />}
      title='Usage'
      text={
        usage
          ? `${money(usage.included.used, usage.currency)} of ${money(usage.included.limit, usage.currency)} AI use this month.`
          : 'AI use by agent, person and model.'
      }
      picture={<Squares share={share} />}
    />
  )
}

function ActivityRow() {
  return (
    <WideRow
      icon={<PixelIcon rows={['##.#', '#.##', '.###', '##.#']} />}
      title='Activity'
      tag={
        <span className='rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground'>
          Coming soon
        </span>
      }
      text='What each agent did, and who changed what.'
      picture={<Squares share={0.4} soon />}
    />
  )
}
