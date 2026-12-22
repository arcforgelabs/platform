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
import { FutureActions } from '@/components/future-action'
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
      <Page title='Agents'>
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
        {(claws) => (
          <>
            <Agents
              planned={claws.some(
                (c) => !!c.account && accounts?.some((a) => a.id === c.account)
              )}
              claws={claws}
              selfHosted={selfHosted.gateways}
              pending={selfHosted.pending}
              search={search}
              view={view}
              filter={filter}
              onFilter={setFilter}
            />
          </>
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

function Agents({
  planned,
  claws,
  selfHosted,
  pending,
  search,
  view,
  filter,
  onFilter,
}: {
  planned: boolean
  claws: Claw[]
  selfHosted: SelfHostedGateway[]
  pending: boolean
  search: string
  view: View
  filter: Filter
  onFilter: (f: Filter) => void
}) {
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
  if (!agents.length)
    return pending ? (
      <p role='status'>Loading Local agents…</p>
    ) : (
      <EmptyAgents />
    )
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
  const row = view === 'list'
  const renderAgent = (agent: Agent) =>
    agent.kind === 'native' ? (
      <ClawCard claw={agent.claw} layout={row ? 'row' : 'poster'} />
    ) : (
      <SelfHostedCard gateway={agent.gateway} status={agent.status} row={row} />
    )
  return (
    <>
      <div className='mb-4 flex flex-wrap items-center justify-between gap-3'>
        <StatusChips
          filter={filter}
          onFilter={onFilter}
          counts={{
            all: found.length,
            online: found.filter((c) => stateOf(c) === 'online').length,
            offline: found.filter((c) => stateOf(c) === 'offline').length,
            unknown: found.filter((c) => stateOf(c) === 'unknown').length,
          }}
        />
        {planned && (
          <FutureActions actions={['Systems', 'Customize an agent']} />
        )}
      </div>
      {found.length === 0 ? (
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

// As Blacksmith's Run History chips: a count per state, one picked at a
// time. Pick the picked chip again to show all.
function StatusChips({
  filter,
  onFilter,
  counts,
}: {
  filter: Filter
  onFilter: (f: Filter) => void
  counts: Record<Filter, number>
}) {
  const chips: { key: Filter; label: string; dot?: string }[] = [
    { key: 'all', label: 'All' },
    { key: 'online', label: 'Online', dot: 'bg-ok' },
    { key: 'offline', label: 'Offline', dot: 'bg-warn' },
    // Shown only while some agent has no status yet.
    ...(counts.unknown > 0 || filter === 'unknown'
      ? [
          {
            key: 'unknown' as const,
            label: 'Unknown',
            dot: 'bg-muted-foreground/60',
          },
        ]
      : []),
  ]
  return (
    <div className='flex flex-wrap gap-2' role='group' aria-label='Status'>
      {chips.map((c) => {
        const on = filter === c.key
        return (
          <button
            key={c.key}
            type='button'
            aria-pressed={on}
            onClick={() => onFilter(on ? 'all' : c.key)}
            className={cn(
              'flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition-colors',
              on
                ? 'border-foreground/40 bg-muted text-strong'
                : 'text-muted-foreground hover:text-foreground'
            )}
          >
            {c.dot && (
              <span
                aria-hidden
                className={cn('size-1.5 rounded-full', c.dot)}
              />
            )}
            {c.label}
            <span className='font-mono tabular-nums'>{counts[c.key]}</span>
          </button>
        )
      })}
    </div>
  )
}
