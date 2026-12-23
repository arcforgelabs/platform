import { useEffect, useState } from 'react'
import { Link, useSearch } from '@tanstack/react-router'
import {
  Cable,
  Columns3,
  ContactRound,
  LayoutGrid,
  ChevronDown,
  ListFilter,
  RotateCcw,
  Ellipsis,
  Laptop,
  ListTree,
  Plus,
  Search,
  Upload,
} from 'lucide-react'
import { type Claw, homeAgent, useClaws } from '@/lib/api'
import { consolePreview } from '@/lib/console-preview'
import {
  type SelfHostedGateway,
  useSelfHostedGateways,
} from '@/lib/local-gateways-api'
import { matches } from '@/lib/search'
import { cn } from '@/lib/utils'
import {
  useIsMobile,
  useDrawerLayout,
  usePhoneHeader,
} from '@/hooks/use-mobile'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import {
  Popover,
  PopoverTrigger,
  PopoverContent,
} from '@/components/ui/popover'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { EmptyState } from '@/components/empty-state'
import { useOrganisation } from '@/components/layout/use-organisation'
import { Page, QueryView } from '@/components/page'
import { AgentBackups, AgentImport } from '@/features/backups'
import { ConnectComputerDialog } from '@/features/onboarding/connect-computer'
import { PairGatewayDialog } from '@/features/onboarding/local-gateway'
import { AgentDetails } from './agent-details'
import { ClawCard } from './claw-card'
import { EmptyAgents } from './empty-agents'
import { SelfHostedCard } from './self-hosted-card'
import { TwoStepNudge } from './two-step-nudge'

type Filter = 'all' | 'online' | 'offline' | 'unknown'
type LocalStatus = NonNullable<SelfHostedGateway['remote']>['status']
export type Agent =
  | { kind: 'native'; id: string; claw: Claw }
  | {
      kind: 'self-hosted'
      id: string
      gateway: SelfHostedGateway
      status: LocalStatus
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

  const [search, setSearch] = useState('')
  const [sort, setSort] = useState<Sort>('default')
  const [filter, setFilter] = useState<Filter>('all')
  const [pairOpen, setPairOpen] = useState(false)
  const [connectOpen, setConnectOpen] = useState(false)

  const list = useAgentList(
    query.data ?? [],
    selfHosted.gateways,
    filter,
    sort,
    search
  )

  const [selected, setSelected] = useState<string>()
  const compact = useIsMobile('(max-width: 767px)')
  const current = list.shown.find((a) => a.id === selected)
  const close = () => setSelected(undefined)
  if (backup || tool === 'import')
    return (
      <Page title={backup ? 'Backups' : 'Agents'}>
        {backup ? <AgentBackups agent={backup} /> : <AgentImport />}
      </Page>
    )

  return (
    <Page
      title='Agents'
      wide={!!current && !compact}
      toolbar={
        <CollectionToolbar
          status={
            <>
              <Popover>
                <PopoverTrigger asChild>
                  <Button
                    size='icon'
                    variant='ghost'
                    aria-label='Search agents'
                    className={cn(
                      'relative shrink-0 text-muted-foreground data-[state=open]:bg-accent',
                      search.trim() && 'bg-accent text-strong'
                    )}
                  >
                    <Search />
                    {search.trim() && (
                      <span
                        aria-hidden
                        className='absolute end-1 top-1 size-1.5 rounded-full bg-primary'
                      />
                    )}
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  align='end'
                  collisionPadding={12}
                  className='max-w-[calc(100vw-1.5rem)] rounded-xl p-1'
                >
                  <label className='relative block'>
                    <Search
                      aria-hidden
                      className='pointer-events-none absolute inset-s-3 top-1/2 z-10 size-4 -translate-y-1/2 text-muted-foreground'
                    />
                    <Input
                      type='search'
                      aria-label='Search agents'
                      placeholder='Search agents...'
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      className='h-9 rounded-lg border-transparent bg-card ps-9 shadow-none dark:bg-card'
                    />
                  </label>
                </PopoverContent>
              </Popover>
              <FilterSort
                sort={sort}
                onSort={setSort}
                counts={list.counts}
                filter={filter}
                onFilter={setFilter}
              />
              <Button
                variant='ghost'
                size='icon'
                aria-label='Agent details'
                title='Details'
                aria-expanded={!!current}
                disabled={!list.shown.length}
                className='text-muted-foreground aria-expanded:bg-accent aria-expanded:text-strong'
                onClick={() =>
                  setSelected(current ? undefined : list.shown[0]?.id)
                }
              >
                <ListTree />
              </Button>
            </>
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
        />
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
          <div className='flex items-start gap-6'>
            <div className='min-w-0 flex-1'>
              <Agents
                list={list}
                pending={selfHosted.pending}
                filter={filter}
                selected={current?.id}
                select={setSelected}
              />
            </div>
            {current && (
              <AgentDetails
                key={current.id}
                agent={current}
                compact={compact}
                close={close}
              />
            )}
          </div>
        )}
      </QueryView>
    </Page>
  )
}

function useAgentList(
  claws: Claw[],
  selfHosted: SelfHostedGateway[],
  filter: Filter,
  sort: Sort,
  search: string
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

  const primary = homeAgent(claws)
  const agents: Agent[] = [
    ...claws.map((claw): Agent => ({
      kind: 'native',
      id: `native:${claw.account ?? ''}:${claw.name}`,
      claw: claw === primary ? { ...claw, primary: true } : claw,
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
  const results = agents.filter((a) =>
    a.kind === 'native'
      ? matches(search, a.claw.label, a.claw.name)
      : matches(search, a.gateway.name, a.gateway.id)
  )
  const shown = results.filter((c) => filter === 'all' || stateOf(c) === filter)
  if (sort !== 'default') {
    const name = (a: Agent) =>
      a.kind === 'native' ? a.claw.label : a.gateway.name
    const collator = new Intl.Collator(undefined, {
      numeric: true,
      sensitivity: 'base',
    })
    shown.sort(
      (a, b) => (sort === 'asc' ? 1 : -1) * collator.compare(name(a), name(b))
    )
  }
  const counts: Record<Filter, number> = {
    all: results.length,
    online: 0,
    offline: 0,
    unknown: 0,
  }
  for (const agent of results) counts[stateOf(agent)]++
  return { empty: agents.length === 0, search, counts, shown, stateOf }
}

const concepts = [
  ['Directory', ContactRound],
  ['Portfolio', LayoutGrid],
  ['Board', Columns3],
] as const
type Concept = (typeof concepts)[number][0]

function Agents({
  list,
  pending,
  filter,
  selected,
  select,
}: {
  list: ReturnType<typeof useAgentList>
  pending: boolean
  filter: Filter
  selected?: string
  select: (id: string) => void
}) {
  const { empty, shown } = list
  const [concept, setConcept] = useState<Concept | null>(
    consolePreview ? 'Directory' : null
  )
  if (empty)
    return pending ? (
      <p role='status'>Loading Local agents…</p>
    ) : (
      <EmptyAgents />
    )
  const renderAgent = (agent: Agent) => (
    <div
      className={cn(
        'relative h-full cursor-pointer rounded-lg has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring [&>[data-slot=card]]:h-full',
        selected === agent.id && 'ring-2 ring-primary/70'
      )}
      onClick={(e) => {
        if (
          e.target instanceof Element &&
          e.currentTarget.contains(e.target) &&
          !e.target.closest('button,a,input,select,textarea,[role=menuitem]')
        )
          select(agent.id)
      }}
    >
      <button
        type='button'
        aria-pressed={selected === agent.id}
        className='sr-only'
        onClick={() => select(agent.id)}
        aria-label={
          'Details for ' +
          (agent.kind === 'native' ? agent.claw.label : agent.gateway.name)
        }
      />
      {agent.kind === 'native' ? (
        <ClawCard
          details
          claw={agent.claw}
          layout={concept === 'Directory' ? 'row' : 'poster'}
        />
      ) : (
        <SelfHostedCard
          gateway={agent.gateway}
          status={agent.status}
          row={concept === 'Directory'}
        />
      )}
    </div>
  )
  return (
    <>
      {consolePreview && (
        <div
          role='group'
          aria-label='Agent layout'
          className='mb-6 flex flex-wrap items-center gap-x-5 gap-y-1 border-b'
        >
          {concepts.map(([name, Icon]) => (
            <button
              key={name}
              type='button'
              aria-pressed={concept === name}
              onClick={() => setConcept(name)}
              className='flex h-10 items-center gap-1.5 border-b-2 border-transparent text-sm text-muted-foreground transition-colors hover:text-foreground aria-pressed:border-primary aria-pressed:text-foreground max-sm:text-xs'
            >
              <Icon className='size-4 max-sm:hidden' />
              {name}
            </button>
          ))}
        </div>
      )}
      {shown.length === 0 && list.search.trim() ? (
        <NoMatch search={list.search} />
      ) : shown.length === 0 ? (
        <EmptyState
          shape='cards'
          title={
            filter === 'unknown'
              ? 'Every agent has reported its status'
              : `No agents are ${filter} now`
          }
        />
      ) : concept === 'Board' ? (
        <div className='grid grid-cols-[repeat(auto-fit,minmax(min(100%,17rem),1fr))] items-start gap-4'>
          {statuses.map(({ key, label, dot }) => {
            if (key === 'all' || (filter !== 'all' && key !== filter))
              return null
            const group = shown.filter((a) => list.stateOf(a) === key)
            if (!group.length) return null
            return (
              <section
                key={key}
                className='min-w-0 rounded-2xl bg-muted/40 p-2'
              >
                <h2 className='flex items-center gap-2 px-2 pt-1 pb-3 text-sm font-medium'>
                  <span className={cn('size-2 rounded-full', dot)} />
                  {label}
                  <span className='ms-auto text-xs text-muted-foreground'>
                    {group.length}
                  </span>
                </h2>
                <ul className='space-y-2'>
                  {group.map((a) => (
                    <li key={a.id}>{renderAgent(a)}</li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      ) : (
        // Keep the four-column card width (64rem less three 1rem gaps).
        <div
          className={cn(
            'grid auto-rows-fr gap-4',
            concept !== 'Directory'
              ? 'grid-cols-[repeat(auto-fit,min(100%,15.25rem))] justify-center'
              : 'grid-cols-[repeat(auto-fill,minmax(min(100%,26rem),1fr))]'
          )}
        >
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

const orders = [
  { key: 'default', label: 'Default' },
  { key: 'asc', label: 'Name (A-Z)' },
  { key: 'desc', label: 'Name (Z-A)' },
] as const
type Sort = (typeof orders)[number]['key']

function Picker<T extends string>({
  title,
  value,
  options,
  change,
}: {
  title: string
  value: T
  options: readonly { key: T; label: string; dot?: string; count?: number }[]
  change: (key: T) => void
}) {
  const active = options.find((o) => o.key === value)!
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
          variant='ghost'
          className='h-9 w-full justify-between rounded-lg px-2 font-normal data-[state=open]:bg-accent'
        >
          {title}
          <span className='flex items-center gap-2 text-muted-foreground'>
            {active.dot && (
              <span className={cn('size-1.5 rounded-full', active.dot)} />
            )}
            {active.label} <ChevronDown className='size-3.5' />
          </span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align='end' className='w-48 rounded-xl'>
        <DropdownMenuRadioGroup
          value={value}
          onValueChange={(v) => change(v as T)}
          aria-label={title}
        >
          {options.map((o) => (
            <DropdownMenuRadioItem
              key={o.key}
              value={o.key}
              className='gap-2 rounded-lg py-2'
            >
              {o.label}
              {o.count != null && (
                <span className='ms-auto flex items-center gap-2 text-muted-foreground tabular-nums'>
                  {o.dot && (
                    <span className={cn('size-1.5 rounded-full', o.dot)} />
                  )}
                  {o.count}
                </span>
              )}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function FilterSort({
  filter,
  onFilter,
  counts,
  sort,
  onSort,
}: {
  filter: Filter
  onFilter: (f: Filter) => void
  counts: Record<Filter, number>
  sort: Sort
  onSort: (s: Sort) => void
}) {
  const changed = filter !== 'all' || sort !== 'default'
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant='ghost'
          size='icon'
          title='Filter & sort'
          aria-label='Filter & sort'
          className={cn(
            'relative shrink-0 text-muted-foreground data-[state=open]:bg-accent',
            changed && 'bg-accent text-strong'
          )}
        >
          <ListFilter />
          {changed && (
            <span className='absolute end-1 top-1 size-1.5 rounded-full bg-primary' />
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align='end'
        aria-label='Filter & sort'
        collisionPadding={12}
        sideOffset={6}
        className='max-h-[var(--radix-popover-content-available-height)] w-64 max-w-[calc(100vw-24px)] overflow-y-auto rounded-xl p-1.5 shadow-xl'
      >
        <h3 className='px-2 pt-1.5 pb-1 text-xs font-medium text-muted-foreground uppercase'>
          Filters
        </h3>
        <Picker
          title='Status'
          value={filter}
          options={statuses.map((o) => ({ ...o, count: counts[o.key] }))}
          change={onFilter}
        />
        <h3 className='mx-2 mt-1 border-t pt-2 pb-1 text-xs font-medium text-muted-foreground uppercase'>
          Display
        </h3>
        <Picker title='Sort by' value={sort} options={orders} change={onSort} />
        <div className='mx-2 my-1 border-t' />
        <Button
          variant='ghost'
          disabled={!changed}
          className='h-9 w-full justify-start rounded-lg px-2 font-normal'
          onClick={() => {
            onFilter('all')
            onSort('default')
          }}
        >
          <RotateCcw className='size-4 text-muted-foreground' />
          Reset to default
        </Button>
      </PopoverContent>
    </Popover>
  )
}
