import { Link } from '@tanstack/react-router'
import { Bot, Cpu } from 'lucide-react'
import { type Claw, demo, useMe, useClaws } from '@/lib/api'
import { useUsage } from '@/lib/console-api'
import { money } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { AgentAvatar } from '@/components/agent-avatar'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { OpenClawMark } from '@/components/openclaw-mark'

// Home, as the Blacksmith console's home: a greeting, one coloured card for
// the main thing to do (open your agent), tiles with pixel icons for the
// other pages, and big numbers for what is live now. Every number here is
// real data from the same routes as the other pages; a part with no data
// hides.
export function Home() {
  const { data: me } = useMe()
  const first = (me?.name ?? '').split(' ')[0]
  return (
    <>
      <Header title='Home' />
      <Main>
        <div className='mx-auto max-w-6xl md:pt-6'>
          <div className='mb-6 flex items-center gap-2'>
            <h1 className='text-[28px] leading-tight font-normal tracking-tight text-strong max-md:text-2xl'>
              {greeting()}
              {first && `, ${first}`}
            </h1>
            {demo && <Badge variant='outline'>Demo data</Badge>}
          </div>
          <div className='grid items-start gap-4 lg:grid-cols-[1.3fr_1fr]'>
            <div className='grid gap-4'>
              <Hero />
              {/* On a phone the live numbers come next, before the tiles. */}
              <div className='grid gap-4 sm:grid-cols-2 lg:hidden'>
                <AgentsTile />
                <UsageTile />
              </div>
              <Link
                to='/support'
                className='flex items-center gap-5 rounded-xl border bg-card p-5 outline-hidden transition-colors hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring'
              >
                <Glyph
                  rows={[
                    '.####.',
                    '##..##',
                    '#.##.#',
                    '#.##.#',
                    '##..##',
                    '.####.',
                  ]}
                />
                <div>
                  <span className='text-lg font-normal text-strong'>
                    Support
                  </span>
                  <p className='mt-0.5 text-sm text-muted-foreground'>
                    Ask the Arc Forge team. We answer by email.
                  </p>
                </div>
              </Link>
            </div>
            <div className='hidden gap-4 lg:grid'>
              <AgentsTile />
              <UsageTile />
            </div>
          </div>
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

// The coloured card: the first agent that is online, with Open.
function Hero() {
  const { data: claws } = useClaws()
  const claw: Claw | undefined =
    claws?.find((c) => c.status === 'online') ?? claws?.[0]
  return (
    <div className='relative flex min-h-52 flex-col justify-end overflow-hidden rounded-xl bg-primary p-6 pt-24 text-primary-foreground sm:pt-6'>
      {claw && (
        <AgentAvatar
          claw={claw}
          className='absolute end-6 top-6 size-14 opacity-90 sm:size-24'
        />
      )}
      {claw ? (
        <>
          <h2 className='text-2xl font-normal'>
            {claw.label}
            {claw.status === 'online'
              ? ' is ready'
              : claw.status
                ? ` is ${claw.status}`
                : ''}
          </h2>
          <p className='mt-1 mb-4 max-w-sm opacity-80'>
            Open your agent to give it a task. You sign in with your Arc Forge
            account.
          </p>
          <div>
            <Button
              asChild
              className='rounded-full bg-primary-foreground text-primary hover:bg-primary-foreground/90'
            >
              <a href={claw.url} target='_blank' rel='noopener noreferrer'>
                <OpenClawMark className='size-4' /> Open {claw.label}
              </a>
            </Button>
          </div>
        </>
      ) : (
        <>
          <h2 className='text-2xl font-normal'>Create your first agent</h2>
          <p className='mt-1 mb-4 max-w-sm opacity-80'>
            Pick a plan and your agent is ready in minutes.
          </p>
          <div>
            <Button
              asChild
              className='rounded-full bg-primary-foreground text-primary hover:bg-primary-foreground/90'
            >
              <Link to='/create-agent'>Create agent</Link>
            </Button>
          </div>
        </>
      )}
    </div>
  )
}

// Pixel glyphs for the tiles, 6 by 6, as Blacksmith's tile icons.
function Glyph({ rows }: { rows: readonly string[] }) {
  return (
    <div
      aria-hidden
      className='grid shrink-0 grid-cols-6 gap-[3px] text-strong'
    >
      {rows.flatMap((r, y) =>
        [...r].map((c, x) => (
          <span
            key={`${x}-${y}`}
            className={cn(
              'size-[7px] bg-current',
              c === '#' ? '' : 'opacity-15'
            )}
          />
        ))
      )}
    </div>
  )
}

function Stat({
  value,
  label,
  icon: Icon,
  tag,
  children,
}: {
  value: string
  label: string
  icon: React.ElementType
  tag?: string
  children?: React.ReactNode
}) {
  return (
    <div className='relative rounded-xl border bg-card px-5 pt-5 pb-4'>
      {tag && (
        <span className='absolute end-3 top-3 rounded-md border px-1.5 py-px text-[11px] text-strong'>
          {tag}
        </span>
      )}
      <div className='font-number text-6xl leading-none font-medium text-strong tabular-nums'>
        {value}
      </div>
      <div className='mt-3 flex items-center gap-2 text-[11px] font-medium tracking-[0.1em] text-muted-foreground uppercase'>
        <Icon className='size-3.5' />
        {label}
      </div>
      {children}
    </div>
  )
}

function AgentsTile() {
  const { data: claws } = useClaws()
  // No box reports a status yet: hide the tile, not a false 0.
  if (!claws || !claws.some((c) => c.status)) return null
  const online = claws.filter((c) => c.status === 'online').length
  return (
    <Link
      to='/agents'
      className='rounded-xl outline-hidden focus-visible:ring-2 focus-visible:ring-ring'
    >
      <Stat
        value={String(online)}
        label='Agents online'
        icon={Bot}
        tag={`of ${claws.length}`}
      />
    </Link>
  )
}

function UsageTile() {
  const { data: usage } = useUsage()
  if (!usage) return null
  const { used, limit } = usage.included
  const pct = Math.min(100, Math.round((used / limit) * 100))
  return (
    <Link
      to='/usage'
      className='rounded-xl outline-hidden focus-visible:ring-2 focus-visible:ring-ring'
    >
      <Stat
        value={money(used, usage.currency)}
        label='AI used this month'
        icon={Cpu}
        tag={`Limit ${money(limit, usage.currency)}`}
      >
        <div
          className='mt-4 h-2 overflow-hidden rounded-full bg-muted'
          role='meter'
          aria-label='Included plan used'
          aria-valuenow={pct}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className='h-full bg-[repeating-linear-gradient(90deg,var(--color-primary)_0_6px,transparent_6px_8px)]'
            style={{ width: `${pct}%` }}
          />
        </div>
        <div className='mt-2 text-xs text-muted-foreground'>{pct}% used</div>
      </Stat>
    </Link>
  )
}
