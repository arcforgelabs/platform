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
import { getJson, useMe } from '@/lib/api'
import { money } from '@/lib/format'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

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
    queryFn: ({ pageParam }) =>
      getJson<Spend>(
        '/api/accounts/' +
          id +
          '/spend?range=' +
          range +
          (pageParam ? '&before=' + pageParam : '')
      ),
    getNextPageParam: (page) => (page.more ? page.days[0]?.date : undefined),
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
  const total = days.reduce((n, d) => n + d.computerCents, 0)
  const fmt = (n: number) => money(n / 100, 'AUD')
  return (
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
        <Tabs value={range} onValueChange={setRange}>
          <TabsList aria-label='Spend period' className='flex h-auto flex-wrap'>
            {['7', '30', '90', 'all'].map((r) => (
              <TabsTrigger key={r} value={r}>
                {r === 'all' ? 'All time' : 'Last ' + r + ' days'}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>
      <div>
        <h2 className='text-base font-medium'>Daily computer spend</h2>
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
          <p className='text-sm'>
            {fmt(total)}{' '}
            {q.hasNextPage ? 'across loaded days' : 'in recorded charges'}
            {days.some((d) => d.pending) && ' · Includes pending charges'}
          </p>
          <div className='h-56'>
            <ResponsiveContainer width='100%' height='100%'>
              <LineChart data={days}>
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
                <Line
                  dataKey='computerCents'
                  name='Computers'
                  stroke='var(--primary)'
                  strokeWidth={2}
                  dot={{ r: 2 }}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <details>
            <summary className='cursor-pointer text-sm'>Daily charges</summary>
            <ul className='max-h-64 overflow-auto'>
              {days.map((d) => (
                <li
                  className='flex justify-between border-b py-2 text-sm'
                  key={d.date}
                >
                  <time>{d.date}</time>
                  {d.pending ? 'Pending ' : ''}
                  {fmt(d.computerCents)}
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
        Subscription, token and backup costs are unavailable here.
      </p>
    </Card>
  )
}
