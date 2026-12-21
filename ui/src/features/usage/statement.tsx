import { useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { ApiError, getJson, sendJson } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'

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
const date = (ms: number) => new Date(ms).toISOString().slice(0, 10)
function amount(minor: number, currency: string) {
  const formatter = new Intl.NumberFormat('en-AU', {
    style: 'currency',
    currency,
    currencyDisplay: 'code',
  })
  return formatter.format(
    minor / 10 ** (formatter.resolvedOptions().maximumFractionDigits ?? 2)
  )
}

export function OrganisationStatement({
  accountId,
  fallback = null,
}: {
  accountId: string
  fallback?: React.ReactNode
}) {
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
    return fallback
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
      <p role='status'>
        Billing records need review before we can show a combined statement.
      </p>
    )
  const invoices = pages.flatMap((p) =>
    p.state === 'observed' ? p.invoices : []
  )
  return (
    <Card className='gap-5 rounded-2xl p-5'>
      <h2 className='text-lg font-medium'>Organisation billing</h2>
      <dl className='grid gap-5 sm:grid-cols-3'>
        {[
          ['Prepaid balance', amount(first.prepaidAudMinor, 'AUD')],
          [
            'Latest invoices paid',
            amount(first.latestInvoicesPaidMinor, first.currency),
          ],
          [
            'Invoice credit applied',
            amount(first.latestInvoicesCreditAppliedMinor, first.currency),
          ],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className='text-sm text-muted-foreground'>{label}</dt>
            <dd className='mt-1 font-number text-xl tabular-nums'>{value}</dd>
          </div>
        ))}
      </dl>
      <p className='text-xs text-muted-foreground'>
        Prepaid balance uses recorded credits and charges, including pending
        usage. Invoice totals cover the latest paid invoice for each
        subscription. Dates are UTC.
      </p>
      {first.profile && (
        <div className='space-y-3 border-t pt-4 text-sm'>
          <h3 className='font-medium'>Invoice profile</h3>
          <p className='break-words text-muted-foreground'>
            {[first.profile.name, first.profile.email, first.profile.country]
              .filter(Boolean)
              .join(' · ') || 'Details unavailable'}
          </p>
          <div className='flex flex-wrap items-center justify-between gap-3'>
            <span>
              {first.profile.card
                ? first.profile.card.brand + ' •••• ' + first.profile.card.last4
                : 'Default card unavailable'}
            </span>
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
        </div>
      )}
      <details>
        <summary className='cursor-pointer text-sm'>
          Paid service periods
        </summary>
        {first.periods.map((p) => (
          <p className='py-2 text-sm' key={p.orderId}>
            Order {p.orderId} · Paid until{' '}
            {new Date(p.paidThrough)
              .toISOString()
              .replace('T', ' ')
              .slice(0, 19)}{' '}
            UTC
          </p>
        ))}
      </details>
      <h3 className='font-medium'>Invoice history</h3>
      {!invoices.length ? (
        <p>No invoices issued yet.</p>
      ) : (
        <ul className='divide-y'>
          {invoices.map((i) => (
            <li
              key={i.id}
              className='flex flex-wrap items-center justify-between gap-3 py-3 text-sm'
            >
              <div>
                <p className='font-medium'>{i.reference ?? 'Invoice'}</p>
                <p className='text-muted-foreground'>
                  {date(i.issuedAt)} · {i.status}
                </p>
              </div>
              <div className='text-right tabular-nums'>
                {amount(i.totalMinor, i.currency)}
                <p className='text-xs text-muted-foreground'>
                  Paid {amount(i.paidMinor, i.currency)}
                </p>
              </div>
              {i.hosted && (
                <a
                  className='underline underline-offset-4'
                  href={path + '/' + encodeURIComponent(i.id)}
                  target='_blank'
                  rel='noreferrer'
                  aria-label={
                    'View invoice ' + (i.reference ?? date(i.issuedAt))
                  }
                >
                  View invoice
                </a>
              )}
            </li>
          ))}
        </ul>
      )}
      {pages.some((p) => p.state === 'observed' && p.historyIncomplete) && (
        <p role='status'>Some older invoices are unavailable.</p>
      )}
      {query.hasNextPage && (
        <Button
          variant='outline'
          disabled={query.isFetching}
          onClick={() => void query.fetchNextPage()}
        >
          Older invoices
        </Button>
      )}
    </Card>
  )
}
