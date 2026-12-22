import { useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { ApiError, getJson, sendJson } from '@/lib/api'
import { consolePreview } from '@/lib/console-preview'
import { Button } from '@/components/ui/button'
import { Credits, IncludedUsage } from '@/features/onboarding/cloud-agent'
import { FilterSelect } from './filter-select'

type Invoice = {
  id: string
  reference: string | null
  status: string
  issuedAt: number
  currency: string
  totalMinor: number
  paidMinor: number
  hosted: boolean
}
type Statement =
  | { state: 'review' }
  | {
      state: 'observed'
      accountId: string
      currency: string
      profile?: {
        name: string | null
        email: string | null
        country: string | null
        card: { brand: string; last4: string } | null
        canUpdate: boolean
      } | null
      prepaidAudMinor: number
      latestInvoicesPaidMinor: number
      latestInvoicesCreditAppliedMinor: number
      periods: { orderId: string; paidThrough: number; paidMinor: number }[]
      invoices: Invoice[]
      nextCursor: string | null
      historyIncomplete: boolean
    }
const displayDate = (ms: number) =>
  new Date(ms).toLocaleDateString('en-AU', {
    timeZone: 'UTC',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
const date = (ms: number) => new Date(ms).toISOString().slice(0, 10)
function amount(minor: number, currency: string) {
  const formatter = new Intl.NumberFormat('en-AU', {
    style: 'currency',
    currency,
    currencyDisplay: currency === 'AUD' ? 'symbol' : 'code',
  })
  return (
    (currency === 'AUD' ? 'A' : '') +
    formatter.format(
      minor / 10 ** (formatter.resolvedOptions().maximumFractionDigits ?? 2)
    )
  )
}

export function OrganisationStatement({
  accountId,
  fallback = null,
  overview = false,
}: {
  accountId: string
  fallback?: React.ReactNode
  overview?: boolean
}) {
  const [status, setStatus] = useState('')
  const [month, setMonth] = useState('')
  const [opening, setOpening] = useState(false)
  const [failed, setFailed] = useState(false)
  async function updateMethod() {
    setOpening(true)
    setFailed(false)
    try {
      const { url } = await sendJson<{ url: string }>(
        'POST',
        '/api/accounts/' + encodeURIComponent(accountId) + '/billing/portal'
      )
      if (new URL(url).origin !== 'https://billing.stripe.com')
        throw new Error('Invalid portal')
      window.location.assign(url)
    } catch {
      setFailed(true)
      setOpening(false)
    }
  }
  const path =
    '/api/accounts/' + encodeURIComponent(accountId) + '/billing/statement'
  const query = useInfiniteQuery({
    queryKey: ['statement', path],
    initialPageParam: '',
    queryFn: ({ pageParam }) =>
      getJson<Statement>(
        path + (pageParam ? '?after=' + encodeURIComponent(pageParam) : '')
      ),
    getNextPageParam: (page) =>
      page.state === 'observed' ? page.nextCursor : null,
    retry: false,
    gcTime: 0,
  })
  if (query.error instanceof ApiError && query.error.status === 404)
    return overview && consolePreview ? (
      <Credits account={accountId} compact />
    ) : (
      fallback
    )
  if (query.isPending) return <p role='status'>Loading billing details…</p>
  if (query.isError)
    return (
      <div role='alert'>
        Billing details are unavailable.{' '}
        <Button variant='outline' onClick={() => void query.refetch()}>
          Retry billing
        </Button>
      </div>
    )
  const pages = query.data.pages
  const first = pages[0]
  if (
    first.state !== 'observed' ||
    pages.some((p) => p.state !== 'observed' || p.accountId !== accountId)
  )
    return (
      <p role='status' className='text-sm text-muted-foreground'>
        Your statement is under review.
      </p>
    )
  const invoices = pages.flatMap((p) =>
    p.state === 'observed' ? p.invoices : []
  )
  const paid = (
    <div className='rounded-xl bg-card p-5'>
      <p className='text-sm text-muted-foreground'>Latest invoices paid</p>
      <p className='mt-1 text-xl font-semibold'>
        {amount(first.latestInvoicesPaidMinor, first.currency)}
      </p>
      {!!first.latestInvoicesCreditAppliedMinor && (
        <p className='text-xs text-muted-foreground'>
          Invoice credit applied{' '}
          {amount(first.latestInvoicesCreditAppliedMinor, first.currency)}
        </p>
      )}
    </div>
  )
  const periods = !overview && first.periods.length > 0 && (
    <div className='text-xs text-muted-foreground'>
      {first.periods.map((p) => (
        <details key={p.orderId}>
          <summary className='cursor-pointer'>
            Paid until {displayDate(p.paidThrough)} (UTC)
          </summary>
          <p className='mt-1 break-all'>Order {p.orderId}</p>
          <time dateTime={new Date(p.paidThrough).toISOString()}>
            {new Date(p.paidThrough)
              .toISOString()
              .replace('T', ' ')
              .slice(0, 19)}{' '}
            UTC
          </time>
        </details>
      ))}
    </div>
  )
  const visible = invoices.filter(
    (i) =>
      (!status || i.status === status) && date(i.issuedAt).startsWith(month)
  )
  return (
    <div className='mx-auto w-full max-w-[1080px] space-y-8'>
      <div className='grid gap-3 @lg/content:grid-cols-2'>
        {consolePreview ? (
          <>
            <IncludedUsage account={accountId} fallback={paid}>
              {periods}
            </IncludedUsage>
            <Credits account={accountId} compact>
              <div className='mt-5 flex items-center justify-between gap-2 text-sm'>
                <span className='text-muted-foreground'>
                  Paid on latest invoices
                </span>
                <span>
                  {amount(first.latestInvoicesPaidMinor, first.currency)}
                </span>
              </div>
              {!!first.latestInvoicesCreditAppliedMinor && (
                <p className='text-xs text-muted-foreground'>
                  Credit applied{' '}
                  {amount(
                    first.latestInvoicesCreditAppliedMinor,
                    first.currency
                  )}
                </p>
              )}
            </Credits>
          </>
        ) : (
          <>
            <div className='rounded-xl bg-card p-5'>
              <p className='text-sm text-muted-foreground'>Prepaid balance</p>
              <p className='mt-1 text-2xl font-semibold'>
                {amount(first.prepaidAudMinor, 'AUD')}
              </p>
              {periods}
            </div>
            {paid}
          </>
        )}{' '}
      </div>
      {!overview && (
        <>
          {first.profile && (
            <section className='space-y-4'>
              <h2 className='px-3 text-lg font-semibold'>Payment details</h2>
              <div className='flex flex-wrap items-center justify-between gap-3 px-3'>
                <span className='text-xl font-medium'>
                  {first.profile.card
                    ? first.profile.card.brand +
                      ' •••• ' +
                      first.profile.card.last4
                    : 'Default card unavailable'}
                </span>
                {first.profile.card && (
                  <span className='rounded-md bg-muted px-2 py-1 text-xs'>
                    Default
                  </span>
                )}
                {first.profile.canUpdate && (
                  <Button
                    variant='outline'
                    disabled={opening}
                    onClick={() => void updateMethod()}
                  >
                    {opening ? 'Opening Stripe…' : 'Update payment method'}
                  </Button>
                )}
              </div>
              {failed && <p role='alert'>Stripe did not open. Try again.</p>}
              <div className='px-3 pt-5'>
                <h2 className='text-lg font-semibold'>Billing information</h2>
                <p className='text-sm text-muted-foreground'>
                  These details appear on your invoices.
                </p>
              </div>
              <dl className='divide-y rounded-xl bg-card px-4 text-sm'>
                {[
                  ['Name', first.profile.name],
                  ['Invoice email', first.profile.email],
                  ['Country', first.profile.country],
                ].map(([k, v]) => (
                  <div
                    key={k}
                    className='grid grid-cols-[minmax(6rem,1fr)_3fr] gap-2 py-3'
                  >
                    <dt className='text-muted-foreground'>{k}</dt>
                    <dd className='break-all'>{v || 'Unavailable'}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
          <section className='space-y-4 px-3'>
            <h2 className='text-lg font-semibold'>Invoices</h2>
            {!!invoices.length && (
              <div className='flex flex-wrap gap-2 text-sm'>
                <FilterSelect
                  aria-label='Invoice month'
                  value={month}
                  onChange={(e) => setMonth(e.target.value)}
                >
                  <option value=''>All dates</option>
                  {Array.from(
                    new Set(invoices.map((i) => date(i.issuedAt).slice(0, 7)))
                  ).map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </FilterSelect>
                <FilterSelect
                  aria-label='Invoice status'
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                >
                  <option value=''>All statuses</option>
                  {Array.from(new Set(invoices.map((i) => i.status))).map(
                    (v) => (
                      <option key={v}>{v}</option>
                    )
                  )}
                </FilterSelect>
              </div>
            )}
            {!invoices.length ? (
              <p>No invoices issued yet.</p>
            ) : (
              <div className='overflow-x-auto'>
                <table
                  className='w-full text-left text-sm'
                  aria-label='Invoice history'
                >
                  <thead className='text-xs text-muted-foreground'>
                    <tr>
                      <th className='py-3 font-medium'>Date (UTC)</th>
                      <th className='hidden font-medium @lg/content:table-cell'>
                        Type
                      </th>
                      <th className='font-medium'>Reference</th>
                      <th className='font-medium'>Status</th>
                      <th className='text-right font-medium'>Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {!visible.length && (
                      <tr>
                        <td colSpan={5}>No matching invoices loaded.</td>
                      </tr>
                    )}
                    {visible.map((i) => (
                      <tr key={i.id} className='border-t'>
                        <td className='py-4 pr-2'>{displayDate(i.issuedAt)}</td>
                        <td className='hidden @lg/content:table-cell'>
                          Subscription
                        </td>
                        <td className='max-w-36 break-words'>
                          {i.hosted ? (
                            <a
                              className='underline underline-offset-4'
                              href={path + '/' + encodeURIComponent(i.id)}
                              target='_blank'
                              rel='noreferrer'
                              aria-label={
                                'View invoice ' +
                                (i.reference ?? date(i.issuedAt))
                              }
                            >
                              {i.reference ?? 'View invoice'}
                            </a>
                          ) : (
                            (i.reference ?? 'Invoice')
                          )}
                        </td>
                        <td>
                          <span className='rounded-md bg-muted px-2 py-1 text-xs capitalize'>
                            {i.status}
                          </span>
                        </td>
                        <td className='text-right tabular-nums'>
                          {amount(i.totalMinor, i.currency)}
                          {i.paidMinor !== i.totalMinor && (
                            <p className='text-xs text-muted-foreground'>
                              Paid {amount(i.paidMinor, i.currency)}
                            </p>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {pages.some(
              (p) => p.state === 'observed' && p.historyIncomplete
            ) && <p role='status'>Some older invoices are unavailable.</p>}
            {query.hasNextPage && (
              <Button
                variant='outline'
                disabled={query.isFetching}
                onClick={() => void query.fetchNextPage()}
              >
                Older invoices
              </Button>
            )}
          </section>
        </>
      )}
    </div>
  )
}
