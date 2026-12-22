import { useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ApiError, getJson, useMe } from '@/lib/api'
import { money } from '@/lib/format'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { OrganisationStatement } from './statement'

type Day = {
  date: string
  computersMinor: number | null
  tokensMinor: number | null
  backupsMinor: number | null
  pending: boolean
}
type Usage = {
  version: 1
  accountId: string
  currency: 'AUD'
  timeZone: 'UTC'
  days: Day[]
  through: number
  nextCursor: string | null
}
type Spend = {
  days: { date: string; computerCents: number; pending: boolean }[]
  currency: 'AUD'
  more: boolean
}
export function RecordedSpend() {
  const me = useMe()
  const [selection, select] = useState<string>()
  const [range, setRange] = useState('30')
  const allowed = me.data?.accounts?.filter((a) => a.role === 'owner') ?? []
  const id =
    selection === undefined
      ? allowed[0]?.id
      : allowed.find((a) => a.id === selection)?.id
  const q = useInfiniteQuery({
    queryKey: ['spend', id, range],
    enabled: Boolean(id),
    initialPageParam: '',
    queryFn: async ({
      pageParam,
    }): Promise<{
      days: Day[]
      nextCursor: string | null
      through?: number
    }> => {
      const root = '/api/accounts/' + id
      const filter =
        '?range=' +
        range +
        (pageParam ? '&before=' + encodeURIComponent(pageParam) : '')
      try {
        const page = await getJson<Usage>(root + '/billing/usage' + filter)
        if (
          page.version === 1 &&
          page.accountId === id &&
          page.currency === 'AUD' &&
          page.timeZone === 'UTC'
        )
          return page
        throw new Error('Invalid spend')
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) throw error
      }
      const page = await getJson<Spend>(root + '/spend' + filter)
      return {
        days: page.days.map((d) => ({
          date: d.date,
          computersMinor: d.computerCents,
          tokensMinor: null,
          backupsMinor: null,
          pending: d.pending,
        })),
        nextCursor: page.more ? page.days[0].date : null,
      }
    },
    getNextPageParam: (page) => page.nextCursor,
    gcTime: 0,
    retry: false,
  })
  if (me.isPending) return <p role='status'>Loading organisations…</p>
  if (me.isError)
    return (
      <Button onClick={() => void me.refetch()}>
        Retry loading organisations
      </Button>
    )
  if (!id)
    return <p role='status'>Organisation spend is available to owners.</p>
  const days =
    q.data?.pages
      .slice()
      .reverse()
      .flatMap((p) => p.days) ?? []
  const fmt = (n: number | null) =>
    n === null ? 'Unavailable' : money(n / 100, 'AUD')
  const services = [
    ['computersMinor', 'Computers'],
    ['tokensMinor', 'Tokens'],
    ['backupsMinor', 'Backups'],
  ] as const
  const totals = services.map(([key, label]) => {
    const amounts = days.map((d) => d[key]).filter((n) => n !== null)
    const value = amounts.reduce((a, b) => a + b, 0)
    return {
      key,
      label,
      value: amounts.length && Number.isSafeInteger(value) ? value : null,
      partial: amounts.length > 0 && amounts.length < days.length,
    }
  })
  const through = q.data?.pages[0]?.through
  const chart = days.flatMap((d, i) =>
    i && Date.parse(d.date) - Date.parse(days[i - 1].date) > 86400000
      ? [
          {
            date: new Date(Date.parse(days[i - 1].date) + 86400000)
              .toISOString()
              .slice(0, 10),
          },
          d,
        ]
      : [d]
  )
  return (
    <div className='grid min-w-0 gap-6'>
      <Card className='gap-5 rounded-2xl p-5'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          {allowed.length === 1 ? (
            <span className='text-sm'>{allowed[0].name}</span>
          ) : (
            <select
              aria-label='Organisation'
              className='rounded-lg border bg-background p-2'
              value={id}
              onChange={(e) => select(e.target.value)}
            >
              {allowed.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          )}
          <Tabs
            className='w-full sm:w-auto'
            value={range}
            onValueChange={setRange}
          >
            <TabsList
              aria-label='Spend period'
              className='grid h-auto w-full grid-cols-2 sm:flex sm:w-fit'
            >
              {['7', '30', '90', 'all'].map((r) => (
                <TabsTrigger key={r} value={r}>
                  {r === 'all' ? 'All time' : 'Last ' + r + ' days'}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </div>
        <div>
          <h2 className='text-base font-medium'>Usage overview</h2>
          <p className='text-xs text-muted-foreground'>
            Prepaid usage · AUD excluding GST · UTC
          </p>
        </div>
        {q.isPending ? (
          <p role='status'>Loading spend…</p>
        ) : q.isError ? (
          <div role='alert'>
            Spend unavailable.{' '}
            <Button variant='outline' onClick={() => void q.refetch()}>
              Retry
            </Button>
          </div>
        ) : !days.length ? (
          <p role='status'>
            No prepaid computer charges recorded for this period.
          </p>
        ) : (
          <>
            <dl className='grid gap-4 sm:grid-cols-3'>
              {totals.map((t) => (
                <div key={t.key}>
                  <dt className='text-sm text-muted-foreground'>{t.label}</dt>
                  <dd className='font-number text-xl'>
                    {fmt(t.value)}
                    {t.partial ? ' · Partial' : ''}
                  </dd>
                </div>
              ))}
            </dl>
            <p className='text-sm'>
              {fmt(totals[0].value)} for computers{' '}
              {q.hasNextPage ? 'across loaded days' : 'in recorded charges'}
              {days.some((d) => d.pending) && ' · Includes pending charges'}
            </p>
            {through && (
              <p className='text-xs text-muted-foreground'>
                Through {new Date(through).toISOString().slice(0, 10)} UTC ·
                Gaps have no recorded charges.
              </p>
            )}
            <div className='h-56'>
              <ResponsiveContainer width='100%' height='100%'>
                <LineChart data={chart}>
                  <XAxis
                    dataKey='date'
                    tickFormatter={(v: string) => v.slice(5)}
                    minTickGap={24}
                    fontSize={12}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tickFormatter={fmt}
                    width={75}
                    fontSize={12}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    formatter={(v) => fmt(Number(v))}
                    contentStyle={{
                      background: 'var(--card)',
                      borderRadius: 12,
                      border: '1px solid var(--border)',
                    }}
                  />
                  {totals.map(
                    (t, i) =>
                      t.value !== null && (
                        <Line
                          key={t.key}
                          dataKey={t.key}
                          name={t.label}
                          stroke={
                            [
                              'var(--primary)',
                              'var(--chart-2)',
                              'var(--chart-3)',
                            ][i]
                          }
                          strokeWidth={2}
                          dot={{ r: 2 }}
                          isAnimationActive={false}
                        />
                      )
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>
            <details>
              <summary className='cursor-pointer text-sm'>
                Daily charges
              </summary>
              <ul className='max-h-64 overflow-auto'>
                {days.map((d) => (
                  <li
                    className='flex justify-between border-b py-2 text-sm'
                    key={d.date}
                  >
                    <time>{d.date}</time>
                    {d.pending ? 'Pending ' : ''}
                    <span>
                      {totals.map(
                        (t) =>
                          d[t.key] !== null && (
                            <span key={t.key} className='block'>
                              {t.label} {fmt(d[t.key])}
                            </span>
                          )
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
            {q.hasNextPage && (
              <Button
                variant='outline'
                disabled={q.isFetching}
                onClick={() => void q.fetchNextPage()}
              >
                Load earlier charges
              </Button>
            )}
          </>
        )}
        <p className='text-xs text-muted-foreground'>
          Only recorded charges are included. Unavailable costs are excluded.
        </p>
      </Card>
      <OrganisationStatement key={id} accountId={id} />
    </div>
  )
}
