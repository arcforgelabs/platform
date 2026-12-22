import { useState, useEffect } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { ChevronDown } from 'lucide-react'
import { ApiError, getJson } from '@/lib/api'
import { Button } from '@/components/ui/button'

type Choice = { id: string; name: string }
type Page = {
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
export function SessionActivity(props: {
  account: string
  viewer: string
  members: Choice[]
  agents: Choice[]
}) {
  return <History key={props.account + '/' + props.viewer} {...props} />
}
function History({
  account,
  viewer,
  members,
  agents,
}: {
  account: string
  viewer: string
  members: Choice[]
  agents: Choice[]
}) {
  const [person, choosePerson] = useState('')
  const [agent, chooseAgent] = useState('')
  const [days, range] = useState(7)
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
      getJson<Page>(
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
  const max = Math.max(1, ...Object.values(first.counts))
  const people = members.filter((m) => first.present.includes(m.id))
  return (
    <section className='space-y-5' aria-label='Activity'>
      <header className='flex flex-wrap items-center justify-between gap-2'>
        <h2 className='text-xl font-semibold'>Agent activity</h2>
        <Button variant='outline' onClick={() => refresh(Date.now() + 1)}>
          Refresh
        </Button>
      </header>
      <div className='flex flex-wrap items-center gap-2'>
        {['Sessions', 'Current work'].map((label, i) => (
          <Button
            key={label}
            aria-pressed={current === !!i}
            variant={current === !!i ? 'default' : 'outline'}
            onClick={() => showCurrent(!!i)}
          >
            {label}
          </Button>
        ))}
        <span className='relative inline-flex max-w-full items-center'>
          <select
            className='max-w-full appearance-none truncate rounded-lg border bg-card py-2 ps-3 pe-9 text-sm'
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
            className='pointer-events-none absolute end-3 size-4 text-muted-foreground'
          />
        </span>
        <span className='relative inline-flex max-w-full items-center'>
          <select
            className='max-w-full appearance-none truncate rounded-lg border bg-card py-2 ps-3 pe-9 text-sm'
            aria-label='Agent'
            value={agent}
            onChange={(e) => chooseAgent(e.target.value)}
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
            className='pointer-events-none absolute end-3 size-4 text-muted-foreground'
          />
        </span>
        <span className='relative inline-flex max-w-full items-center'>
          <select
            className='max-w-full appearance-none truncate rounded-lg border bg-card py-2 ps-3 pe-9 text-sm'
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
            className='pointer-events-none absolute end-3 size-4 text-muted-foreground'
          />
        </span>
      </div>
      <figure className='space-y-3 rounded-xl border p-4'>
        <figcaption>
          {first.total} {first.total === 1 ? 'session' : 'sessions'} by last
          activity · UTC
        </figcaption>
        {first.total > 0 && (
          <div className='flex h-24 items-end gap-1'>
            {Array.from({ length: days }, (_, i) => {
              const date = new Date(start + i * day).toISOString().slice(0, 10)
              const n = first.counts[date] ?? 0
              return (
                <span
                  key={date}
                  title={date + ' · ' + n}
                  className='max-w-10 flex-1 rounded-t bg-primary'
                  style={{ height: (100 * n) / max + '%' }}
                >
                  <span className='sr-only'>
                    {date} · {n}
                  </span>
                </span>
              )
            })}
          </div>
        )}
        <p className='text-sm text-muted-foreground'>
          Last sync {new Date(first.observedAt).toLocaleString()}
        </p>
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
      {!rows.length && <p role='status'>No matching sessions.</p>}
      <ol className='divide-y'>
        {rows.map((row) => (
          <li
            key={row.sessionId}
            className='flex flex-wrap justify-between gap-2 py-3 text-sm'
          >
            <div>
              <strong>
                {agents.find((a) => a.id === row.agentId)?.name ?? 'Agent'}
              </strong>{' '}
              ·{' '}
              {row.actor === 'automation'
                ? 'Automation'
                : (members.find((m) => m.id === row.memberId)?.name ??
                  'Unknown')}
              <p>{row.status}</p>
            </div>
            <time dateTime={new Date(row.lastActivity).toISOString()}>
              {new Date(row.lastActivity).toLocaleString()}
            </time>
          </li>
        ))}
      </ol>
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
