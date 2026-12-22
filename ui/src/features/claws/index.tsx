import { useEffect, useState } from 'react'
import { Link, useSearch } from '@tanstack/react-router'
import {
  Cable,
  ChevronDown,
  Laptop,
  LayoutGrid,
  List,
  Plus,
  Upload,
} from 'lucide-react'
import { useAccounts } from '@/lib/accounts-api'
import { type Claw, useClaws } from '@/lib/api'
import {
  type SelfHostedGateway,
  useSelfHostedGateways,
} from '@/lib/local-gateways-api'
import { matches } from '@/lib/search'
import { cn } from '@/lib/utils'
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
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { EmptyState } from '@/components/empty-state'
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
  const { backup, tool } = useSearch({ from: '/_authenticated/agents' })
  const query = useClaws()
  const { data: accounts } = useAccounts()
  const selfHosted = useSelfHostedGateways(
    backup || tool === 'import' ? [] : (accounts ?? [])
  )
  const [search, setSearch] = useState('')
  const [view, setView] = useState<View>(savedView)
  const [filter, setFilter] = useState<Filter>('all')
  const [pairOpen, setPairOpen] = useState(false)
  const [connectOpen, setConnectOpen] = useState(false)

  const list = useAgentList(
    query.data ?? [],
    selfHosted.gateways,
    search,
    filter
  )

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
    <Page title='Agents'>
      <TwoStepNudge />
      <CollectionToolbar
        search={search}
        onSearch={setSearch}
        label='Search agents by name or address'
        placeholder='Search agents'
        status={
          <StatusFilter
            counts={list.counts}
            filter={filter}
            onFilter={setFilter}
          />
        }
        action={
          <div className='flex'>
            <Button asChild className='rounded-e-none'>
              <Link to='/create-agent'>
                <Plus /> Create agent
              </Link>
            </Button>
            <DropdownMenu modal={false}>
              <Tooltip>
                <TooltipTrigger asChild>
                  <DropdownMenuTrigger asChild>
                    <Button
                      size='icon'
                      aria-label='More ways to add an agent'
                      className='rounded-s-none border-s border-primary-foreground/20'
                    >
                      <ChevronDown />
                    </Button>
                  </DropdownMenuTrigger>
                </TooltipTrigger>
                <TooltipContent side='bottom'>More ways to add</TooltipContent>
              </Tooltip>
              <DropdownMenuContent align='end' className='w-52'>
                <DropdownMenuItem asChild>
                  <Link to='/agents' search={{ tool: 'import' }}>
                    <Upload /> Import agent
                  </Link>
                </DropdownMenuItem>
                {!!accounts?.length && (
                  <DropdownMenuItem onSelect={() => setConnectOpen(true)}>
                    <Laptop /> Connect a computer
                  </DropdownMenuItem>
                )}
                {!!accounts?.length && (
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
      {!!accounts?.length && (
        <ConnectComputerDialog
          accounts={accounts}
          open={connectOpen}
          onOpenChange={setConnectOpen}
        />
      )}
      {!!accounts?.length && (
        <PairGatewayDialog
          accounts={accounts}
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
            search={search}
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
  search: string,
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
  const found = agents.filter((agent) =>
    agent.kind === 'native'
      ? matches(
          search,
          agent.claw.label,
          agent.claw.name,
          new URL(agent.claw.url).host
        )
      : matches(search, agent.gateway.name, agent.gateway.accountName)
  )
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
  const shown = found.filter((c) => filter === 'all' || stateOf(c) === filter)
  const counts: Record<Filter, number> = {
    all: found.length,
    online: 0,
    offline: 0,
    unknown: 0,
  }
  for (const agent of found) counts[stateOf(agent)]++
  return { empty: agents.length === 0, counts, shown }
}

function Agents({
  list,
  pending,
  search,
  view,
  filter,
}: {
  list: ReturnType<typeof useAgentList>
  pending: boolean
  search: string
  view: View
  filter: Filter
}) {
  const { empty, counts, shown } = list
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
      {counts.all === 0 ? (
        <NoMatch search={search} />
      ) : shown.length === 0 ? (
        <EmptyState
          item='ghost'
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
        <div className='grid gap-4 sm:grid-cols-2 xl:grid-cols-4'>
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
          className='shrink-0 gap-2 px-2 text-sm font-medium data-[state=open]:bg-accent'
          aria-label={`Filter by status, ${active.label} ${counts[filter]}`}
        >
          {active.dot && (
            <span
              aria-hidden
              className={cn('size-2 rounded-full', active.dot)}
            />
          )}
          {active.label}
          <span className='text-muted-foreground tabular-nums'>
            {counts[filter]}
          </span>
          <ChevronDown className='size-3.5 text-muted-foreground' />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align='start' className='w-48'>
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
