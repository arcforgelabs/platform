import { Link } from '@tanstack/react-router'
import { Activity, Cpu, LifeBuoy, Plus } from 'lucide-react'
import { type Claw, demo, useMe, useClaws } from '@/lib/api'
import { useUsage } from '@/lib/console-api'
import { money } from '@/lib/format'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { ClawCard } from '@/features/claws/claw-card'

// Home: a greeting, the main agent's card, and a column of three rows:
// Support, Usage (with real spend when known) and Activity (Coming soon).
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
            <div className='grid gap-3'>
              <HomeLink to='/support' icon={LifeBuoy} label='Support' />
              <UsageLink />
              <div className='relative flex items-center gap-3 overflow-hidden rounded-xl border border-dashed px-5 py-4 text-muted-foreground'>
                <Activity className='size-4' />
                Activity
                <span className='ms-auto rounded-md border border-primary/40 bg-primary/10 px-1.5 py-px text-[11px] font-medium text-primary'>
                  Coming soon
                </span>
              </div>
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

// One quiet row in the right column (Samuel, 24 Nov 2026: Support, Usage,
// then Activity as Coming soon; only items that have pages are links).
function HomeLink({
  to,
  icon: Icon,
  label,
  children,
}: {
  to: '/support' | '/usage'
  icon: React.ElementType
  label: string
  children?: React.ReactNode
}) {
  return (
    <Link
      to={to}
      className='flex items-center gap-3 rounded-xl border bg-card px-5 py-4 text-strong outline-hidden transition-colors hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring'
    >
      <Icon className='size-4 text-muted-foreground' />
      {label}
      {children}
    </Link>
  )
}

// Usage, with this month's AI spend on the right when the data is there.
function UsageLink() {
  const { data: usage } = useUsage()
  return (
    <HomeLink to='/usage' icon={Cpu} label='Usage'>
      {usage && (
        <span className='ms-auto text-sm text-muted-foreground tabular-nums'>
          {money(usage.included.used, usage.currency)} of{' '}
          {money(usage.included.limit, usage.currency)}
        </span>
      )}
    </HomeLink>
  )
}
