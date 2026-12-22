import { useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowUpRight, Cpu, Wallet } from 'lucide-react'
import { getJson, ApiError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  minimumCredits,
  parseCreditAmount,
  quickCredits,
  quoteCredits,
} from '../../../worker/billing/credit-quote'
import type { Identity } from './new-agent'

type Snapshot = {
  state: string
  accountId: string
  currency: string
  asOf: number
  expiresAt: number
  revision: string
}
type Funding = Snapshot & {
  prepaidE8: number
  heldE8: number
  settledNotPostedE8: number
  availableE8: number
}
type Rate = Snapshot & {
  unit: string
  sku: string
  region: string
  hourlyE8: number
  minimumHoldE8: number
  supplierPriceVersion: string
  fxVersion: string
}
const aud = (n: number) =>
  'A$' +
  (n / 100).toLocaleString('en-AU', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
function useSnapshot<T extends Snapshot>(account: string, kind: string) {
  const query = useQuery({
    queryKey: ['credit-preview', kind, account],
    queryFn: () =>
      getJson<T>(
        '/api/accounts/' + encodeURIComponent(account) + '/billing/' + kind
      ),
    retry: false,
    gcTime: 0,
    refetchInterval: 20000,
  })
  const d = query.data
  const [clock, tick] = useState(Date.now)
  useEffect(() => {
    if (!d || !Number.isSafeInteger(d.expiresAt) || d.expiresAt <= Date.now())
      return
    const timer = setTimeout(
      () => tick(Date.now()),
      Math.min(2147483647, d.expiresAt - Date.now() + 1)
    )
    return () => clearTimeout(timer)
  }, [d])
  const now = Math.max(clock, query.dataUpdatedAt)
  const valid =
    !query.isError &&
    d?.accountId === account &&
    d.currency === 'AUD' &&
    d.revision &&
    Number.isSafeInteger(d.asOf) &&
    Number.isSafeInteger(d.expiresAt) &&
    d.asOf <= now &&
    now < d.expiresAt
  return {
    data: valid ? d : undefined,
    loading: query.isPending,
    denied: query.error instanceof ApiError && query.error.status === 403,
  }
}

function FundingPreview() {
  const [custom, setCustom] = useState(false)
  const [value, setValue] = useState('')
  const cents = parseCreditAmount(value)
  let quote
  if (cents !== null) {
    try {
      quote = quoteCredits(cents)
    } catch {
      quote = undefined
    }
  }
  return (
    <div className='mt-5 grid gap-4 border-t pt-4 text-sm'>
      <fieldset>
        <legend className='mb-2 font-medium'>Credits to add</legend>
        <div className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
          {quickCredits.map((n) => (
            <Button
              key={n}
              variant='outline'
              className='aria-pressed:border-primary aria-pressed:bg-primary/10'
              aria-pressed={!custom && cents === n}
              onClick={() => {
                setCustom(false)
                setValue(String(n / 100))
              }}
            >
              A${n / 100}
            </Button>
          ))}
          <Button
            variant='outline'
            className='aria-pressed:border-primary aria-pressed:bg-primary/10'
            aria-pressed={custom}
            onClick={() => {
              setCustom(true)
              setValue('')
            }}
          >
            Custom
          </Button>
        </div>
      </fieldset>
      {custom && (
        <div className='grid gap-2'>
          <Label htmlFor='credit-amount'>
            Amount in AUD · minimum A${minimumCredits / 100}
          </Label>
          <Input
            id='credit-amount'
            inputMode='decimal'
            maxLength={9}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            aria-invalid={Boolean(value && !quote)}
          />
          {value && !quote && (
            <p role='alert'>
              Enter a valid credit amount with up to two decimal places.
            </p>
          )}
        </div>
      )}
      {quote && (
        <dl className='grid gap-2 tabular-nums' aria-live='polite'>
          {[
            ['Credits', quote.credits],
            ['Service fee (15%)', quote.fee],
            ['Total before tax', quote.subtotal],
          ].map(([label, n]) => (
            <div
              key={label}
              className='flex justify-between gap-2 last:border-t last:pt-2 last:font-medium'
            >
              <dt>{label}</dt>
              <dd>{aud(Number(n))}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className='text-xs text-muted-foreground'>
        Preview only. Any applicable tax is calculated at checkout. Fees and tax
        don’t add credits.
      </p>
    </div>
  )
}

export function Credits({ account }: { account: string }) {
  const [show, setShow] = useState(false)
  const { data: b, loading, denied } = useSnapshot<Funding>(account, 'funding')
  if (denied)
    return <p role='status'>Only the organisation owner can view credits.</p>
  const valid =
    b?.state === 'verified' &&
    [b.prepaidE8, b.heldE8, b.settledNotPostedE8, b.availableE8].every(
      (n) => Number.isSafeInteger(n) && n >= 0
    ) &&
    b.prepaidE8 - b.heldE8 - b.settledNotPostedE8 === b.availableE8
  return (
    <div className='rounded-xl border bg-card p-5'>
      <div className='flex flex-wrap items-center justify-between gap-4'>
        <div>
          <h2 className='flex items-center gap-2 text-sm text-muted-foreground'>
            <Wallet className='size-4' />
            <span>Available credits</span>
            <span className='rounded-md border px-1.5 py-0.5 text-xs'>
              Preview
            </span>
          </h2>
          <p className='mt-1 text-2xl font-semibold tabular-nums'>
            {valid
              ? aud(b.availableE8 / 1e6)
              : loading
                ? 'Loading…'
                : b?.state === 'pending'
                  ? 'Pending'
                  : 'Unavailable'}
          </p>
        </div>
        <Button aria-expanded={show} onClick={() => setShow(!show)}>
          {show ? 'Close' : 'Fund account'}
        </Button>
      </div>
      {valid && (
        <div className='mt-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground'>
          <span>Prepaid {aud(b.prepaidE8 / 1e6)}</span>
          <span>On hold {aud(b.heldE8 / 1e6)}</span>
          <span>Unposted {aud(b.settledNotPostedE8 / 1e6)}</span>
        </div>
      )}
      {show && <FundingPreview />}
    </div>
  )
}
function Estimate({
  account,
  local,
}: {
  account: string
  local: React.ReactNode
}) {
  const { data: r, loading } = useSnapshot<Rate>(account, 'compute-estimate')
  const valid =
    r?.state === 'quoted' &&
    r.unit === 'hour' &&
    r.region &&
    r.sku &&
    r.supplierPriceVersion &&
    r.fxVersion &&
    Number.isSafeInteger(r.hourlyE8) &&
    r.hourlyE8 > 0 &&
    Number.isSafeInteger(r.hourlyE8 * 730) &&
    Number.isSafeInteger(r.minimumHoldE8) &&
    r.minimumHoldE8 >= 0
  return (
    <div className='rounded-xl border bg-card p-5'>
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <h2 className='flex items-center gap-2 font-medium'>
          <Cpu className='size-4' />
          Cloud compute
        </h2>
        {local}
      </div>
      <div className='my-4 flex flex-wrap items-baseline justify-between gap-2 border-y py-4 text-sm'>
        <span>Estimated monthly cost</span>
        <span className='text-lg font-medium'>
          {valid
            ? aud((r.hourlyE8 * 730) / 1e6)
            : loading
              ? 'Loading…'
              : 'Unavailable'}
        </span>
      </div>
      <p className='text-sm text-muted-foreground'>
        {valid
          ? 'Based on 730 hours of compute. Actual usage may vary.'
          : 'A current compute rate is needed to estimate this agent’s monthly cost.'}
      </p>
    </div>
  )
}

export function CloudAgent({
  local,
  draft,
  edit,
  account,
  name,
}: {
  account: string
  name?: string
  local: React.ReactNode
  draft: Identity
  edit: () => void
}) {
  return (
    <div className='mt-7 grid items-start gap-5 md:grid-cols-[minmax(15rem,2fr)_3fr]'>
      <div className='space-y-5 rounded-xl border bg-card p-5'>
        <div className='flex items-center gap-4'>
          <img
            className='size-14'
            src={draft.avatar || '/lobsterdex/crimson.svg'}
            alt=''
          />
          <div className='min-w-0'>
            <h2 className='truncate font-semibold'>{draft.name}</h2>
            <p className='truncate text-sm text-muted-foreground'>{name}</p>
          </div>
        </div>
        <div className='grid gap-2'>
          {draft.template && (
            <p className='text-sm text-muted-foreground'>{draft.template}</p>
          )}
          <Button variant='outline' onClick={edit}>
            Edit identity
          </Button>
        </div>
      </div>
      <div className='grid gap-4'>
        <Estimate account={account} local={local} />
        <Credits key={account} account={account} />
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <Link
            to='/usage'
            search={{ account }}
            className='inline-flex w-fit items-center gap-1 text-sm font-medium hover:underline'
          >
            View usage and credits
            <ArrowUpRight className='size-4' />
          </Link>
          <Button disabled>Create agent</Button>
        </div>
        <p className='text-xs text-muted-foreground'>
          Preview only. Payments and cloud creation are disabled.
        </p>
      </div>
    </div>
  )
}
