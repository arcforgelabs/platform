import { useState, useEffect } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Activity, Bot, ChevronDown, RefreshCw, Search } from 'lucide-react'
import { ApiError, getJson } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { MemberFeed } from './member-activity'

type Choice = { id: string; name: string }
export type SessionPage = {
  sessions: {
    sessionId: string
    lastActivity: number
    agentId: string
    actor: 'member' | 'unknown' | 'automation'
    memberId: string | null
    status: string
  }[]
  counts: Record<string, number>
  total: number
  present: string[]
  observedAt: number
  nextCursor: string | null
}
const day = 86400000

// The People owner passes only verified choices from the selected account.
// Do not substitute box names for inventory agent IDs.
type ActivityProps = {
  account: string
  viewer: string
  members: Choice[]
  profile?: { id: string; name: string; role: string }
  agents: Choice[]
}
export function SessionActivity(props: ActivityProps) {
  return (
    <History
      key={JSON.stringify([props.account, props.viewer, props.profile?.id])}
      {...props}
    />
  )
}
function History({ account, viewer, members, agents, profile }: ActivityProps) {
  const [person, choosePerson] = useState(profile ? 'member:' + profile.id : '')
  const [agent, chooseAgent] = useState('')
  const [days, range] = useState(profile ? 30 : 7)
  const [search, setSearch] = useState('')
  const [current, showCurrent] = useState(false)
  const [until, refresh] = useState(() => Date.now() + 1)
  useEffect(() => {
    const timer = window.setInterval(() => refresh(Date.now() + 1), 60000)
    return () => window.clearInterval(timer)
  }, [])
  const start = Math.floor((until - 1) / day) * day - (days - 1) * day
  const params = new URLSearchParams({
    from: String(start),
    until: String(until),
    current: current ? '1' : '0',
  })
  if (person.startsWith('member:')) params.set('person', person.slice(7))
  else if (person) params.set('actor', person)
  if (agent) params.set('agent', agent)
  const path =
    '/api/accounts/' + account + '/session-activity?' + params.toString()
  const query = useInfiniteQuery({
    queryKey: ['people-sessions', viewer, path],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      getJson<SessionPage>(
        path + (pageParam ? '&cursor=' + encodeURIComponent(pageParam) : '')
      ),
    getNextPageParam: (p) => p.nextCursor,
    retry: false,
    gcTime: 0,
  })
  if (
    query.error instanceof ApiError &&
    [403, 404].includes(query.error.status)
  )
    return <p role='status'>Session history unavailable.</p>
  if (query.error)
    return (
      <Button onClick={() => refresh(Date.now() + 1)}>Reload activity</Button>
    )
  if (!query.data) return <p role='status'>Loading activity…</p>
  const first = query.data.pages[0]
  const rows = query.data.pages.flatMap((p) => p.sessions)
  if (profile)
    return (
      <MemberFeed
        profile={profile}
        data={first}
        rows={rows}
        agents={agents}
        days={days}
        setDays={range}
        search={search}
        setSearch={setSearch}
        start={start}
        more={query.hasNextPage}
        loading={query.isFetching}
        next={() => void query.fetchNextPage()}
      />
    )
  const max = Math.max(0, ...Object.values(first.counts))
  const people = members.filter((m) => first.present.includes(m.id))
  const dateLabel = (at: number) =>
    new Date(at).toLocaleDateString('en-AU', {
      timeZone: 'UTC',
      day: 'numeric',
      month: 'short',
    })
  const term = search.trim().toLowerCase()
  const grouped = new Map<
    string,
    { row: SessionPage['sessions'][number]; name: string; by: string }[]
  >()
  for (const row of rows) {
    const name = agents.find((a) => a.id === row.agentId)?.name ?? 'Agent'
    const by =
      row.actor === 'automation'
        ? 'Automation'
        : (members.find((m) => m.id === row.memberId)?.name ?? 'Unknown')
    if (
      ![name, by, row.status].some((text) => text.toLowerCase().includes(term))
    )
      continue
    const date = new Date(row.lastActivity).toISOString().slice(0, 10)
    if (!grouped.has(date)) grouped.set(date, [])
    grouped.get(date)?.push({ row, name, by })
  }
  return (
    <section className='space-y-4' aria-label='Activity'>
      <header className='flex flex-wrap items-center gap-2 border-b'>
        {['Sessions', 'Current work'].map((label, i) => (
          <button
            type='button'
            key={label}
            aria-pressed={current === !!i}
            className='border-b-2 border-transparent px-3 py-2 text-sm font-medium text-muted-foreground hover:text-foreground aria-pressed:border-primary aria-pressed:text-foreground'
            onClick={() => showCurrent(!!i)}
          >
            {label}
          </button>
        ))}
        <Button
          variant='ghost'
          size='icon'
          className='ms-auto'
          aria-label='Refresh'
          onClick={() => refresh(Date.now() + 1)}
        >
          <RefreshCw />
        </Button>
      </header>
      <div className='flex flex-wrap items-center gap-2'>
        <label className='flex h-9 min-w-0 basis-full items-center gap-2 rounded-lg border bg-card px-3 text-sm sm:flex-1 sm:basis-48'>
          <Search className='size-4 shrink-0 text-muted-foreground' />
          <input
            type='search'
            className='min-w-0 flex-1 bg-transparent'
            aria-label='Search loaded sessions'
            placeholder='Search loaded sessions…'
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <span className='relative inline-flex max-w-full min-w-0 items-center max-sm:min-w-[110px] max-sm:flex-1'>
          <select
            className='h-9 max-w-full min-w-0 appearance-none truncate rounded-lg border bg-card ps-3 pe-8 text-sm max-sm:w-full max-sm:ps-2 max-sm:pe-6 max-sm:text-xs'
            aria-label='Person'
            value={person}
            onChange={(e) => choosePerson(e.target.value)}
          >
            <option value=''>Everyone</option>
            <option value='automation'>Automation</option>
            <option value='unknown'>Unknown actor</option>
            {members.map((m) => (
              <option key={m.id} value={'member:' + m.id}>
                {m.name}
              </option>
            ))}
          </select>
          <ChevronDown
            aria-hidden
            className='pointer-events-none absolute end-3 size-4 text-muted-foreground max-sm:end-1.5'
          />
        </span>
        <span className='relative inline-flex max-w-full min-w-0 items-center max-sm:min-w-[110px] max-sm:flex-1'>
          <select
            className='h-9 max-w-full min-w-0 appearance-none truncate rounded-lg border bg-card ps-3 pe-8 text-sm max-sm:w-full max-sm:ps-2 max-sm:pe-6 max-sm:text-xs'
            aria-label='Agent'
            value={agent}
            onChange={(e) => {
              chooseAgent(e.target.value)
              choosePerson('')
              setSearch('')
            }}
          >
            <option value=''>All agents</option>
            {agents.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
          <ChevronDown
            aria-hidden
            className='pointer-events-none absolute end-3 size-4 text-muted-foreground max-sm:end-1.5'
          />
        </span>
        <span className='relative inline-flex max-w-full min-w-0 items-center max-sm:min-w-[110px] max-sm:flex-1'>
          <select
            className='h-9 max-w-full min-w-0 appearance-none truncate rounded-lg border bg-card ps-3 pe-8 text-sm max-sm:w-full max-sm:ps-2 max-sm:pe-6 max-sm:text-xs'
            aria-label='Period'
            value={days}
            onChange={(e) => range(Number(e.target.value))}
          >
            {[1, 7, 30, 90].map((d) => (
              <option key={d} value={d}>
                {d === 1 ? 'Today' : d + ' days'}
              </option>
            ))}
          </select>
          <ChevronDown
            aria-hidden
            className='pointer-events-none absolute end-3 size-4 text-muted-foreground max-sm:end-1.5'
          />
        </span>
      </div>
      <figure className='rounded-2xl border bg-card px-4 py-3 text-xs text-muted-foreground'>
        <figcaption className='flex flex-wrap items-center gap-2'>
          <Activity className='size-4 text-primary' />
          <strong className='font-medium text-foreground'>
            {current ? 'Current work' : 'Sessions by last activity'}
          </strong>
          <span className='ms-auto'>
            {first.total} {first.total === 1 ? 'session' : 'sessions'} · UTC
          </span>
        </figcaption>
        {!current && first.total > 0 && max > 0 && (
          <div className='mt-7 mb-1 flex h-9 items-end gap-0.5 border-b'>
            {Array.from({ length: days }, (_, i) => {
              const date = new Date(start + i * day).toISOString().slice(0, 10)
              const n = first.counts[date] ?? 0
              return (
                <div
                  key={date}
                  className='flex h-full min-w-0 flex-1 items-end justify-center'
                  title={date + ' · ' + n}
                >
                  <div
                    className='relative w-full max-w-14 rounded-t-sm bg-primary/50 hover:bg-primary data-[today=true]:bg-primary'
                    data-today={i === days - 1}
                    style={{ height: (100 * n) / max + '%' }}
                  >
                    <span className='sr-only'>
                      {date} · {n}
                    </span>
                    {n > 0 && (days <= 7 || (n === max && days <= 30)) && (
                      <span
                        aria-hidden
                        className='absolute -top-5 left-1/2 -translate-x-1/2 text-foreground'
                      >
                        {n}
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
        <div className='mt-2 flex items-center justify-between gap-2'>
          {!current && (
            <span>
              {dateLabel(start)}
              {days > 1 ? ' – ' + dateLabel(until - 1) : ''}
            </span>
          )}
          <span>
            Last sync{' '}
            {new Date(first.observedAt).toLocaleTimeString('en-AU', {
              hour: '2-digit',
              minute: '2-digit',
              timeZone: 'UTC',
            })}{' '}
            UTC
          </span>
        </div>
      </figure>
      {people.length > 0 && (
        <div className='flex flex-wrap items-center gap-2 text-sm'>
          Active now
          {people.map((m) => (
            <Button
              key={m.id}
              size='sm'
              variant='outline'
              aria-pressed={person === 'member:' + m.id}
              onClick={() =>
                choosePerson(
                  person === 'member:' + m.id ? '' : 'member:' + m.id
                )
              }
            >
              <span
                className='grid size-6 place-items-center rounded-full bg-primary/10 text-xs text-primary'
                aria-hidden
              >
                {m.name.trim().slice(0, 1).toUpperCase()}
              </span>
              {m.name}
            </Button>
          ))}
        </div>
      )}
      {!grouped.size && (
        <p
          role='status'
          className='py-6 text-center text-sm text-muted-foreground'
        >
          {term
            ? 'No matching sessions.'
            : current
              ? 'No work running right now.'
              : 'No sessions in this period.'}
        </p>
      )}
      {Array.from(grouped, ([date, items]) => (
        <section
          key={date}
          className='overflow-hidden rounded-2xl border bg-card'
        >
          <h2 className='border-b px-4 py-3 text-sm font-medium'>
            {new Date(date).toLocaleDateString('en-AU', {
              dateStyle: 'long',
              timeZone: 'UTC',
            })}{' '}
            <span className='ms-1 text-xs font-normal text-muted-foreground'>
              UTC
            </span>
          </h2>
          <ol className='divide-y'>
            {items.map(({ row, name, by }) => (
              <li
                key={row.sessionId}
                className='flex items-center gap-3 p-4 text-sm'
              >
                <span
                  aria-hidden
                  className='grid size-9 shrink-0 place-items-center rounded-full bg-muted'
                >
                  {row.actor === 'member' ? (
                    by.slice(0, 1).toUpperCase()
                  ) : (
                    <Bot className='size-4' />
                  )}
                </span>
                <div className='min-w-0 flex-1'>
                  <strong className='block truncate text-[15px] font-medium'>
                    {name}
                  </strong>
                  <div className='flex flex-wrap items-center gap-2 text-xs text-muted-foreground'>
                    {row.memberId &&
                    members.some((m) => m.id === row.memberId) ? (
                      <Link
                        className='truncate hover:underline'
                        to='/activity'
                        search={{ account, person: row.memberId }}
                      >
                        {by}
                      </Link>
                    ) : (
                      <span className='truncate'>{by}</span>
                    )}
                    ·
                    <span
                      data-state={row.status}
                      className='capitalize data-[state=failed]:text-destructive data-[state=running]:text-ok'
                    >
                      {row.status}
                    </span>
                  </div>
                </div>
                <time
                  className='text-xs text-muted-foreground tabular-nums'
                  dateTime={new Date(row.lastActivity).toISOString()}
                >
                  {new Date(row.lastActivity).toLocaleTimeString('en-AU', {
                    hour: '2-digit',
                    minute: '2-digit',
                    timeZone: 'UTC',
                  })}
                </time>
              </li>
            ))}
          </ol>
        </section>
      ))}
      {query.hasNextPage && (
        <Button
          disabled={query.isFetchingNextPage}
          onClick={() => void query.fetchNextPage()}
        >
          Earlier sessions
        </Button>
      )}
    </section>
  )
}
