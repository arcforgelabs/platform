import { useEffect, useState } from 'react'
import { Link, useSearch } from '@tanstack/react-router'
import {
  Cable,
  ChevronDown,
  Funnel,
  Ellipsis,
  Laptop,
  LayoutGrid,
  List,
  Plus,
  Upload,
} from 'lucide-react'
import { type Claw, useClaws } from '@/lib/api'
import {
  type SelfHostedGateway,
  useSelfHostedGateways,
} from '@/lib/local-gateways-api'
import { cn } from '@/lib/utils'
import { useDrawerLayout, usePhoneHeader } from '@/hooks/use-mobile'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { CollectionToolbar } from '@/components/collection-toolbar'
import { EmptyState } from '@/components/empty-state'
import { useOrganisation } from '@/components/layout/use-organisation'
import { Page, QueryView } from '@/components/page'
import { AgentBackups, AgentImport } from '@/features/backups'
import { ConnectComputerDialog } from '@/features/onboarding/connect-computer'
import { PairGatewayDialog } from '@/features/onboarding/local-gateway'
import { ClawCard } from './claw-card'
import { EmptyAgents } from './empty-agents'
import { SelfHostedCard } from './self-hosted-card'
import { TwoStepNudge } from './two-step-nudge'

type View = 'cards' | 'list'
type Filter = 'all' | 'online' | 'offline' | 'unknown'
type LocalStatus = NonNullable<SelfHostedGateway['remote']>['status']
type Agent =
  | { kind: 'native'; id: string; claw: Claw }
  | {
      kind: 'self-hosted'
      id: string
      gateway: SelfHostedGateway
      status: LocalStatus
    }
const VIEW_KEY = 'agents-view'

function savedView(): View {
  try {
    return localStorage.getItem(VIEW_KEY) === 'list' ? 'list' : 'cards'
  } catch {
    return 'cards'
  }
}

// The code keeps the word claw; people see Agents, the OpenClaw word.
export function Claws() {
  const drawer = useDrawerLayout(),
    phone = usePhoneHeader(),
    tablet = drawer && !phone
  const { backup, tool } =
    useSearch({ from: '/_authenticated/agents', shouldThrow: false }) ?? {}
  const query = useClaws()
  const { active, canCreate } = useOrganisation()

  const selfHosted = useSelfHostedGateways(
    backup || tool === 'import' || !active ? [] : [active]
  )

  const [view, setView] = useState<View>(savedView)
  const [filter, setFilter] = useState<Filter>('all')
  const [pairOpen, setPairOpen] = useState(false)
  const [connectOpen, setConnectOpen] = useState(false)

  const list = useAgentList(query.data ?? [], selfHosted.gateways, filter)

  function pick(v: string) {
    if (v !== 'cards' && v !== 'list') return
    setView(v)
    try {
      localStorage.setItem(VIEW_KEY, v)
    } catch {
      // The choice then lasts for this visit only.
    }
  }

  if (backup || tool === 'import')
    return (
      <Page title={backup ? 'Backups' : 'Agents'}>
        {backup ? <AgentBackups agent={backup} /> : <AgentImport />}
      </Page>
    )

  return (
    <Page
      title='Agents'
      toolbar={
        <CollectionToolbar
          status={
            <StatusFilter
              counts={list.counts}
              filter={filter}
              onFilter={setFilter}
            />
          }
          action={
            <div className='flex'>
              {canCreate && !tablet && (
                <Button asChild className='rounded-e-none'>
                  <Link to='/create-agent'>
                    <Plus /> Create agent
                  </Link>
                </Button>
              )}
              <DropdownMenu modal={false}>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <DropdownMenuTrigger asChild>
                      <Button
                        size='icon'
                        aria-label='More ways to add an agent'
                        variant={tablet || !canCreate ? 'ghost' : 'default'}
                        className={
                          tablet || !canCreate
                            ? 'text-muted-foreground'
                            : 'rounded-s-none border-s border-primary-foreground/20'
                        }
                      >
                        {tablet || !canCreate ? <Ellipsis /> : <ChevronDown />}
                      </Button>
                    </DropdownMenuTrigger>
                  </TooltipTrigger>
                  <TooltipContent side='bottom'>
                    More ways to add
                  </TooltipContent>
                </Tooltip>
                <DropdownMenuContent align='end' className='w-52'>
                  <DropdownMenuItem asChild>
                    <Link to='/agents' search={{ tool: 'import' }}>
                      <Upload /> Import agent
                    </Link>
                  </DropdownMenuItem>
                  {active && (
                    <DropdownMenuItem onSelect={() => setConnectOpen(true)}>
                      <Laptop /> Connect a computer
                    </DropdownMenuItem>
                  )}
                  {active && (
                    <DropdownMenuItem onSelect={() => setPairOpen(true)}>
                      <Cable /> Pair a Local Gateway
                    </DropdownMenuItem>
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          }
        >
          <Tabs value={view} onValueChange={pick}>
            <TabsList aria-label='View'>
              <ViewTab value='cards' label='Cards'>
                <LayoutGrid />
              </ViewTab>
              <ViewTab value='list' label='List'>
                <List />
              </ViewTab>
            </TabsList>
          </Tabs>
        </CollectionToolbar>
      }
    >
      <TwoStepNudge />
      {active && (
        <ConnectComputerDialog
          key={active.id}
          accounts={[active]}
          open={connectOpen}
          onOpenChange={setConnectOpen}
        />
      )}
      {active && (
        <PairGatewayDialog
          selected={active}
          open={pairOpen}
          onOpenChange={setPairOpen}
        />
      )}
      {selfHosted.error && (
        <p role='alert' className='mb-4 text-sm text-destructive'>
          Could not load all Local agents.
        </p>
      )}
      <QueryView query={query} what='The agent list'>
        {() => (
          <Agents
            list={list}
            pending={selfHosted.pending}
            view={view}
            filter={filter}
          />
        )}
      </QueryView>
    </Page>
  )
}

function ViewTab({
  value,
  label,
  children,
}: {
  value: View
  label: string
  children: React.ReactNode
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        {/* The tooltip's own data-state would hide which view is on, so
            the selected one is marked by aria-selected (Samuel, 25 Nov
            2026: a lighter fill and a grey border). */}
        <TabsTrigger
          value={value}
          aria-label={label}
          className='aria-selected:border-border aria-selected:bg-background aria-selected:text-strong aria-selected:shadow-sm dark:aria-selected:border-foreground/15 dark:aria-selected:bg-foreground/10'
        >
          {children}
        </TabsTrigger>
      </TooltipTrigger>
      <TooltipContent side='bottom'>{label}</TooltipContent>
    </Tooltip>
  )
}

function useAgentList(
  claws: Claw[],
  selfHosted: SelfHostedGateway[],
  filter: Filter
) {
  const [now, setNow] = useState(Date.now)
  const nextExpiry = selfHosted.reduce(
    (earliest, { remote }) =>
      remote?.status === 'ready' &&
      remote.readyUntil != null &&
      remote.readyUntil > now
        ? Math.min(earliest, remote.readyUntil)
        : earliest,
    Infinity
  )
  useEffect(() => {
    if (!Number.isFinite(nextExpiry)) return
    const updateClock = () => setNow(Date.now())
    const timer = window.setTimeout(
      updateClock,
      Math.max(0, nextExpiry - Date.now())
    )
    document.addEventListener('visibilitychange', updateClock)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', updateClock)
    }
  }, [nextExpiry])

  const agents: Agent[] = [
    ...claws.map((claw): Agent => ({
      kind: 'native',
      id: `native:${claw.account ?? ''}:${claw.name}`,
      claw,
    })),
    ...selfHosted.map((gateway): Agent => {
      const { remote } = gateway
      const status =
        remote?.status === 'ready' && now >= (remote.readyUntil ?? 0)
          ? 'unavailable'
          : (remote?.status ?? 'disabled')
      return {
        kind: 'self-hosted',
        id: `self-hosted:${gateway.account}:${gateway.id}`,
        gateway,
        status,
      }
    }),
  ]
  // An agent with no status has not reported one: not offline, but
  // Unknown (Samuel, 25 Nov 2026: All 2 with Online 0 and Offline 0).
  const stateOf = (agent: Agent): Filter => {
    if (agent.kind === 'self-hosted') {
      if (agent.status === 'ready') return 'online'
      if (agent.status === 'unavailable') return 'offline'
      return 'unknown'
    }
    const status = agent.claw.status
    return !status ? 'unknown' : status === 'online' ? 'online' : 'offline'
  }
  const shown = agents.filter((c) => filter === 'all' || stateOf(c) === filter)
  const counts: Record<Filter, number> = {
    all: agents.length,
    online: 0,
    offline: 0,
    unknown: 0,
  }
  for (const agent of agents) counts[stateOf(agent)]++
  return { empty: agents.length === 0, counts, shown }
}

function Agents({
  list,
  pending,
  view,
  filter,
}: {
  list: ReturnType<typeof useAgentList>
  pending: boolean
  view: View
  filter: Filter
}) {
  const { empty, shown } = list
  if (empty)
    return pending ? (
      <p role='status'>Loading Local agents…</p>
    ) : (
      <EmptyAgents />
    )
  const row = view === 'list'
  const renderAgent = (agent: Agent) =>
    agent.kind === 'native' ? (
      <ClawCard claw={agent.claw} layout={row ? 'row' : 'poster'} />
    ) : (
      <SelfHostedCard gateway={agent.gateway} status={agent.status} row={row} />
    )
  return (
    <>
      {shown.length === 0 ? (
        <EmptyState
          shape='cards'
          title={
            filter === 'unknown'
              ? 'Every agent has reported its status'
              : `No agents are ${filter} now`
          }
        />
      ) : row ? (
        <ul aria-label='Agents' className='space-y-3'>
          {shown.map((agent) => (
            <li key={agent.id}>{renderAgent(agent)}</li>
          ))}
        </ul>
      ) : (
        // Keep the four-column card width (64rem less three 1rem gaps).
        <div className='grid auto-rows-fr grid-cols-[repeat(auto-fit,min(100%,15.25rem))] justify-center gap-4'>
          {shown.map((agent) => (
            <div key={agent.id} className='[&>*]:h-full'>
              {renderAgent(agent)}
            </div>
          ))}
        </div>
      )}
    </>
  )
}

const statuses: { key: Filter; label: string; dot?: string }[] = [
  { key: 'all', label: 'All agents' },
  { key: 'online', label: 'Online', dot: 'bg-ok' },
  { key: 'offline', label: 'Offline', dot: 'bg-warn' },
  { key: 'unknown', label: 'Unknown', dot: 'bg-muted-foreground' },
]
function StatusFilter({
  filter,
  onFilter,
  counts,
}: {
  filter: Filter
  onFilter: (f: Filter) => void
  counts: Record<Filter, number>
}) {
  const active = statuses.find((s) => s.key === filter)!
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
          variant='ghost'
          size='icon'
          title={
            filter === 'all'
              ? 'Filter by status'
              : active.label + ' · ' + counts[filter]
          }
          className={cn(
            'relative shrink-0 text-muted-foreground data-[state=open]:bg-accent',
            filter !== 'all' && 'bg-accent text-strong'
          )}
          aria-label={`Filter by status, ${active.label} ${counts[filter]}`}
        >
          <Funnel />
          {active.dot && (
            <span
              aria-hidden
              className={cn(
                'absolute end-1 top-1 size-1.5 rounded-full',
                active.dot
              )}
            />
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align='end' className='w-48'>
        <DropdownMenuRadioGroup
          value={filter}
          onValueChange={(value) => onFilter(value as Filter)}
          aria-label='Agent status'
        >
          {statuses.map(({ key, label, dot }) => (
            <DropdownMenuRadioItem key={key} value={key} className='gap-2 py-2'>
              {label}
              <span className='ms-auto flex items-center gap-2 text-muted-foreground tabular-nums'>
                {dot && (
                  <span
                    aria-hidden
                    className={cn('size-1.5 rounded-full', dot)}
                  />
                )}
                {counts[key]}
              </span>
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
