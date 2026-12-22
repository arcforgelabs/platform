import { Bot, Search, ChevronDown } from 'lucide-react'
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import { initials } from '@/lib/format'
import { Button } from '@/components/ui/button'
import type { SessionPage } from './session-activity'

function Avatar({ name, large = false }: { name: string; large?: boolean }) {
  return (
    <span
      aria-hidden
      className={
        'relative grid shrink-0 place-items-center rounded-full bg-linear-to-br from-cyan-700 to-slate-800 font-medium text-white ring-2 ring-white/10 ' +
        (large ? 'size-16 text-xl sm:size-22 sm:text-2xl' : 'size-8 text-xs')
      }
    >
      {initials(name)}
      {!large && (
        <Bot className='absolute -right-1 -bottom-1 size-4 rounded-full bg-background p-0.5 text-cyan-500' />
      )}
    </span>
  )
}

export function MemberFeed({
  profile,
  data,
  rows,
  agents,
  days,
  setDays,
  search,
  setSearch,
  start,
  more,
  loading,
  next,
}: {
  profile: { id: string; name: string; role: string }
  data: SessionPage
  rows: SessionPage['sessions']
  agents: { id: string; name: string }[]
  days: number
  setDays: (n: number) => void
  search: string
  setSearch: (s: string) => void
  start: number
  more: boolean
  loading: boolean
  next: () => void
}) {
  const active = data.present.includes(profile.id)
  const chart = Array.from({ length: days }, (_, i) => {
    const d = new Date(start + i * 86400000)
    return {
      date: d.toLocaleDateString('en-AU', {
        timeZone: 'UTC',
        month: 'short',
        day: 'numeric',
      }),
      sessions: data.counts[d.toISOString().slice(0, 10)] ?? 0,
    }
  })
  const relative = (at: number) => {
    const minutes = Math.floor(Math.max(0, data.observedAt - at) / 60000)
    return minutes < 1
      ? 'Just now'
      : minutes < 60
        ? minutes + 'm'
        : minutes < 1440
          ? Math.floor(minutes / 60) + 'h'
          : Math.floor(minutes / 1440) + 'd'
  }
  const recent = rows
    .filter((r) => r.memberId === profile.id)
    .map((row) => ({
      row,
      name: agents.find((a) => a.id === row.agentId)?.name ?? 'Agent',
    }))
  const filtered = recent.filter(({ name, row }) =>
    (
      name +
      ' ' +
      row.status +
      ' ' +
      new Date(row.lastActivity).toLocaleDateString('en-AU')
    )
      .toLowerCase()
      .includes(search.trim().toLowerCase())
  )
  const latest = recent[0]?.row.lastActivity
  return (
    <article className='mt-9 pb-10'>
      <header className='flex items-center gap-5'>
        <Avatar name={profile.name} large />
        <div className='min-w-0'>
          <div className='flex flex-wrap items-center gap-2'>
            <h2 className='text-2xl font-semibold tracking-tight break-words sm:text-[32px]'>
              {profile.name}
            </h2>
            <span className='rounded-md bg-foreground/10 px-2 py-1 text-xs font-medium capitalize'>
              {profile.role === 'admin' ? 'Administrator' : profile.role}
            </span>
          </div>
          <p className='mt-2 flex items-center gap-2 text-sm'>
            {active ? (
              <>
                <span className='size-2 rounded-full bg-ok ring-2 ring-ok/20' />
                Active session
              </>
            ) : latest ? (
              <time dateTime={new Date(latest).toISOString()}>
                Last active{' '}
                {new Date(latest).toLocaleString('en-AU', {
                  day: 'numeric',
                  month: 'short',
                  hour: 'numeric',
                  minute: '2-digit',
                })}
              </time>
            ) : (
              'No recent sessions'
            )}
          </p>
        </div>
      </header>
      <section className='mt-10 border-b pb-5'>
        <div className='flex flex-wrap justify-between gap-2'>
          <h3 className='text-sm font-semibold'>Usage</h3>
          <p className='text-xs text-muted-foreground'>
            <span className='text-foreground'>
              {data.total} {data.total === 1 ? 'session' : 'sessions'}
            </span>{' '}
            in the last {days} days
          </p>
        </div>
        <div className='mt-3 h-16'>
          <ResponsiveContainer width='100%' height='100%'>
            <AreaChart data={chart} margin={{ left: 4, right: 4, top: 5 }}>
              <defs>
                <linearGradient id='session-fill' x1='0' y1='0' x2='0' y2='1'>
                  <stop offset='0%' stopColor='#62c3dd' stopOpacity={0.23} />
                  <stop offset='100%' stopColor='#62c3dd' stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis
                dataKey='date'
                interval={Math.ceil(days / 5) - 1}
                tickLine={false}
                axisLine={false}
                fontSize={11}
                height={22}
              />
              <Tooltip
                contentStyle={{
                  background: 'var(--card)',
                  border: '1px solid var(--border)',
                  borderRadius: 12,
                  fontSize: 12,
                }}
              />
              <Area
                name='Sessions'
                dataKey='sessions'
                type='monotone'
                stroke='#65bdd5'
                strokeWidth={1.6}
                fill='url(#session-fill)'
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>
      <div className='mt-6 flex flex-wrap items-center justify-between gap-3'>
        <label className='relative max-w-full'>
          <Search className='absolute top-2.5 left-3 size-4 text-muted-foreground' />
          <input
            type='search'
            aria-label='Search sessions'
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={
              'Search ' + profile.name.split(' ')[0] + '\u2019s sessions...'
            }
            className='h-9 w-72 max-w-full rounded-lg bg-card pr-3 pl-9 text-sm'
          />
        </label>
        <label className='relative'>
          <select
            aria-label='Session period'
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className='h-9 appearance-none bg-background pr-6 text-sm'
          >
            {[7, 30, 90].map((n) => (
              <option key={n} value={n}>
                Last {n} days
              </option>
            ))}
          </select>
          <ChevronDown className='pointer-events-none absolute top-3 right-1 size-3' />
        </label>
      </div>
      <h3 className='mt-8 text-sm font-semibold'>Recent</h3>
      <ol className='mt-3 divide-y divide-border/50'>
        {filtered.map(({ name, row }) => (
          <li
            key={row.sessionId}
            className='flex items-start gap-3 py-4 text-sm'
          >
            <Avatar name={profile.name} />
            <div className='min-w-0 flex-1'>
              <p className='truncate font-medium'>{name}</p>
              <p className='mt-1 text-xs text-muted-foreground capitalize'>
                {row.status}
              </p>
            </div>
            <time
              className='text-xs text-muted-foreground'
              title={new Date(row.lastActivity).toLocaleString()}
              dateTime={new Date(row.lastActivity).toISOString()}
            >
              {relative(row.lastActivity)}
            </time>
          </li>
        ))}
      </ol>
      {!filtered.length && (
        <p className='py-6 text-sm text-muted-foreground'>
          {search ? 'No matching sessions.' : 'No sessions in this period.'}
        </p>
      )}
      {more && (
        <Button disabled={loading} onClick={next} variant='outline'>
          Load more sessions
        </Button>
      )}
    </article>
  )
}
