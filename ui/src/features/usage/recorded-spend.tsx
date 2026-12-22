import { useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { CalendarDays, Download } from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ApiError, getJson, useMe } from '@/lib/api'
import { money } from '@/lib/format'
import { Button } from '@/components/ui/button'
import { useOrganisation } from '@/components/layout/use-organisation'
import { FilterSelect } from './filter-select'
import { OrganisationStatement } from './statement'

type Day = {
  date: string
  computersMinor: number | null
  tokensMinor: number | null
  backupsMinor: number | null
  tokenUnits?: number | null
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
  const [group, setGroup] = useState('Product')
  const [interval, setInterval] = useState('Day')
  const [filter, setFilter] = useState('All products')
  const [range, setRange] = useState('30')
  const { active: current } = useOrganisation()
  const id = !me.isError && current?.role === 'owner' ? current.id : undefined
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

  const colors = ['#fb633e', '#489aff', '#a788ff']
  const selected = totals.filter(
    (t) => filter === 'All products' || filter === t.label
  )
  const events = days
    .slice()
    .reverse()
    .flatMap((day) =>
      selected.flatMap((t) =>
        day[t.key] === null
          ? []
          : [
              {
                date: day.date,
                dayPending: day.pending,
                product: t.label,
                cost: day[t.key]!,
                units: t.key === 'tokensMinor' ? day.tokenUnits : null,
              },
            ]
      )
    )
  const rows = new Map<string, Record<string, number>>()
  let previous: string | undefined
  for (const d of days) {
    const date = new Date(d.date)
    if (interval === 'Week')
      date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7))
    const key = date.toISOString().slice(0, 10)

    const step = (interval === 'Week' ? 7 : 1) * 86400000
    if (previous && Date.parse(key) - Date.parse(previous) > step)
      rows.set(
        new Date(Date.parse(previous) + step).toISOString().slice(0, 10),
        {}
      )
    const row = rows.get(key) ?? {}
    for (const t of selected) {
      const v = d[t.key]
      if (v === null) continue
      const name = group === 'Total' ? 'Recorded total' : t.label
      row[name] = (row[name] ?? 0) + v
    }
    previous = key
    rows.set(key, row)
  }
  const chart = Array.from(rows, ([date, row]) => ({ date, ...row }))
  const series =
    group === 'Total'
      ? ['Recorded total']
      : selected.filter((t) => t.value !== null).map((t) => t.label)
  const csv = [
    'Date (UTC),Product,Tokens,Cost (AUD),Day includes pending charges',
    ...events.map((e) =>
      [
        e.date,
        e.product,
        e.units ?? '',
        (e.cost / 100).toFixed(2),
        e.dayPending ? 'Yes' : 'No',
      ].join(',')
    ),
  ].join('\n')
  return (
    <div className='mx-auto grid w-full max-w-[1080px] min-w-0 grid-cols-1 gap-4 pb-8'>
      <div className='flex flex-wrap items-center gap-2'>
        <label className='relative'>
          <CalendarDays className='pointer-events-none absolute top-2 left-3 z-10 size-4' />
          <FilterSelect
            aria-label='Spend period'
            className='pl-9'
            value={range}
            onChange={(e) => setRange(e.target.value)}
          >
            {['7', '30', '90', 'all'].map((r) => (
              <option key={r} value={r}>
                {r === 'all' ? 'All time' : 'Last ' + r + ' days'}
              </option>
            ))}
          </FilterSelect>
        </label>
        <FilterSelect
          aria-label='Filter by product'

          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          {['All products', ...totals.map((t) => t.label)].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </FilterSelect>
      </div>
      <OrganisationStatement key={id} accountId={id} overview />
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
        <p role='status'>No charges recorded for this period.</p>
      ) : (
        <>
          <dl className='grid gap-3 @lg/content:grid-cols-3'>
            {totals.map((t) => (
              <div key={t.key} className='rounded-xl bg-card p-4'>
                <dt className='text-sm text-muted-foreground'>{t.label}</dt>
                <dd className='mt-2 text-xl font-semibold tabular-nums'>
                  {fmt(t.value)}
                  {t.partial && (
                    <span className='ml-2 text-xs font-normal text-muted-foreground'>
                      Partial
                    </span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
          <p className='text-xs text-muted-foreground'>
            AUD excluding GST &middot; UTC{' '}
            {q.hasNextPage && ' \u00b7 Loaded days only'}{' '}
            {days.some((d) => d.pending) && ' \u00b7 Includes pending charges'}
          </p>
          <h2 className='mt-3 text-lg font-medium'>
            Spend per {interval.toLowerCase()}
          </h2>
          <div className='flex flex-wrap items-center gap-2 text-sm'>
            Group by
            <FilterSelect
              aria-label='Group by'
              value={group}
              onChange={(e) => setGroup(e.target.value)}
            >
              <option>Product</option>
              <option>Total</option>
            </FilterSelect>
            <FilterSelect
              aria-label='Interval'
              value={interval}
              onChange={(e) => setInterval(e.target.value)}
            >
              <option>Day</option>
              <option>Week</option>
            </FilterSelect>
          </div>
          <div className='min-w-0 rounded-xl bg-card p-4'>
            {events.length ? (
              <>
                <div className='h-56'>
                  <ResponsiveContainer width='100%' height='100%'>
                    <AreaChart data={chart} margin={{ top: 10, right: 12 }}>
                      <CartesianGrid vertical={false} stroke='var(--border)' />
                      <XAxis
                        dataKey='date'
                        tickFormatter={(v: string) =>
                          new Date(v).toLocaleDateString('en-AU', {
                            day: 'numeric',
                            month: 'short',
                            timeZone: 'UTC',
                          })
                        }
                        minTickGap={18}
                        fontSize={11}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        tickFormatter={fmt}
                        width={54}
                        fontSize={11}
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
                      {series.map((name) => {
                        const color =
                          colors[totals.findIndex((t) => t.label === name)] ??
                          colors[0]
                        return (
                          <Area
                            key={name}
                            dataKey={name}
                            stroke={color}
                            strokeWidth={1.6}
                            fill={color}
                            fillOpacity={0.08}
                            dot={chart.length < 10 ? { r: 2 } : false}
                            isAnimationActive={false}
                          />
                        )
                      })}
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                <div className='mt-2 flex flex-wrap gap-4 text-xs'>
                  {series.map((name) => (
                    <span key={name} className='flex items-center gap-2'>
                      <span
                        className='size-2 rounded-full'
                        style={{
                          background:
                            colors[totals.findIndex((t) => t.label === name)] ??
                            colors[0],
                        }}
                      />
                      {name}
                    </span>
                  ))}
                </div>
              </>
            ) : (
              <p>No recorded charges for this product.</p>
            )}
          </div>
          <div className='mt-4 flex items-center justify-between'>
            <h2 className='text-lg font-medium'>Usage events</h2>
            {!!events.length && (
              <a
                download='usage.csv'
                href={'data:text/csv;charset=utf-8,' + encodeURIComponent(csv)}
                className='flex items-center gap-2 text-sm'
              >
                <Download className='size-4' />
                Export CSV
              </a>
            )}
          </div>
          <div className='max-h-80 overflow-auto'>
            <table
              className='w-full text-left text-sm tabular-nums'
              aria-label='Daily charges'
            >
              <thead className='sticky top-0 bg-background text-xs text-muted-foreground'>
                <tr>
                  <th className='py-3'>Date (UTC)</th>
                  <th>Product</th>
                  <th className='text-right'>Tokens</th>
                  <th className='text-right'>Cost</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e) => (
                  <tr className='border-t' key={e.date + e.product}>
                    <td className='py-3'>
                      {e.date}
                      {e.dayPending && (
                        <span className='ml-1 text-xs text-muted-foreground'>
                          {' '}
                          (day pending)
                        </span>
                      )}
                    </td>
                    <td>{e.product}</td>
                    <td className='text-right'>
                      {e.units?.toLocaleString() ?? '\u2014'}
                    </td>
                    <td className='text-right'>{fmt(e.cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
    </div>
  )
}
