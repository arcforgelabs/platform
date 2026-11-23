import { Link } from '@tanstack/react-router'
import { Bot, Cpu, LifeBuoy, Plus } from 'lucide-react'
import { type Claw, demo, useMe, useClaws } from '@/lib/api'
import { useUsage } from '@/lib/console-api'
import { money } from '@/lib/format'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { ClawCard } from '@/features/claws/claw-card'

// Home: a greeting, the main agent's card, and big numbers for what is live
// now, with Support as one quiet link. Every number here is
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
          <div className='grid items-start gap-4 lg:grid-cols-[1.6fr_1fr]'>
            <MainAgent />
            <div className='grid gap-4 sm:grid-cols-2 lg:grid-cols-1'>
              <AgentsTile />
              <UsageTile />
              <Link
                to='/support'
                className='flex items-center gap-3 rounded-xl border bg-card px-5 py-4 text-strong outline-hidden transition-colors hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring'
              >
                <LifeBuoy className='size-4 text-muted-foreground' />
                Support
              </Link>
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

// The main agent, as its Agents card with a taller picture: the first agent
// that is online (Samuel, 24 Nov 2026: a quick way to the main agent, in the
// Agents page style).
function MainAgent() {
  const { data: claws } = useClaws()
  const claw: Claw | undefined =
    claws?.find((c) => c.status === 'online') ?? claws?.[0]
  if (claw) return <ClawCard claw={claw} layout='feature' />
  return (
    <div className='flex min-h-52 flex-col items-start justify-end gap-3 rounded-xl border bg-card p-6'>
      <h2 className='text-xl font-normal text-strong'>No agent yet</h2>
      <Button asChild>
        <Link to='/create-agent'>
          <Plus /> Create agent
        </Link>
      </Button>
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
