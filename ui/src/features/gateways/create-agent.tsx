import { useState } from 'react'
import { Button } from '@/components/ui/button'

type Host = { computerId: string; gatewayId: string; generation: number }
type Placement =
  { kind: 'new'; offerId: string } | { kind: 'existing'; host: Host }
type Source = { kind: 'template' | 'import'; id: string; revision: string }
type Quote = {
  orderId: string
  quoteRevision: string
  validUntil: number
  amountMinor: number
  recurringMinor: number
  currency: string
  usageTerms: string
}
type Props = {
  accountId: string
  actorId: string
  grantRevision: string
  source: Source
  offerId: string
  // Prechecked for capacity, compatibility, health and whole-host rights.
  eligible: Host[]
  // The authenticated loader must reconcile outstanding orders before
  // rendering. Never substitute null while that lookup is in flight.
  pending: { quote: Quote; placement: Placement } | null
  quote: (request: {
    requestId: string
    source: Source
    placement: Placement
  }) => Promise<Quote>
  // Read only. Unknown outcomes stay locked until definitively reconciled.
  status: (
    orderId: string,
    revision: string
  ) => Promise<'accepted' | 'unaccepted' | 'expired-unaccepted' | 'unknown'>
  accept: (
    orderId: string,
    revision: string
  ) => Promise<'accepted' | 'expired-unaccepted'>
}
export function CreateAgent(props: Props) {
  const { accountId, actorId, grantRevision, source, offerId } = props
  return (
    <Recovery
      key={JSON.stringify([accountId, actorId, grantRevision, source, offerId])}
      {...props}
    />
  )
}
// Clearing a pending order on refresh must not reset an in-flight or
// accepted order to an empty form. A new draft starts a new flow.
function Recovery(props: Props) {
  const revision = props.pending
    ? JSON.stringify([
        props.pending.quote.orderId,
        props.pending.quote.quoteRevision,
      ])
    : null
  const [last, setLast] = useState(revision)
  if (revision && revision !== last) setLast(revision)
  return <Order key={revision ?? last} {...props} />
}
function Order({
  source,
  offerId,
  eligible,
  quote,
  accept,
  status,
  pending,
}: Props) {
  const [selected, select] = useState(() => {
    if (pending?.placement.kind !== 'existing') return ''
    const h = pending.placement.host
    return JSON.stringify([h.computerId, h.gatewayId, h.generation])
  })
  const [requestId, setRequestId] = useState(() => crypto.randomUUID())
  const [offer, setOffer] = useState<Quote | null>(pending?.quote ?? null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [accepted, setAccepted] = useState(false)
  const [submitted, setSubmitted] = useState(!!pending)
  const key = (h: Host) =>
    JSON.stringify([h.computerId, h.gatewayId, h.generation])
  const host = eligible.find((h) => key(h) === selected)
  const missing = !!selected && !host
  async function submit() {
    if (busy || accepted || (missing && !submitted)) return
    setBusy(true)
    setError('')
    try {
      if (!offer) {
        const placement: Placement = host
          ? { kind: 'existing', host }
          : { kind: 'new', offerId }
        setOffer(await quote({ source, placement, requestId }))
      } else {
        if (!submitted && Date.now() >= offer.validUntil) {
          setOffer(null)
          setRequestId(crypto.randomUUID())
          setError('This price expired. Request a new quote.')
          return
        }
        setSubmitted(true)
        const result = await (submitted ? status : accept)(
          offer.orderId,
          offer.quoteRevision
        )
        if (result === 'expired-unaccepted') {
          setSubmitted(false)
          setOffer(null)
          setRequestId(crypto.randomUUID())
          setError('This price expired. Request a new quote.')
        } else if (result === 'unaccepted') setSubmitted(false)
        else if (result === 'accepted') setAccepted(true)
        else throw new Error()
      }
    } catch {
      setError('Couldn’t confirm this request. Retry to check the same order.')
    } finally {
      setBusy(false)
    }
  }
  const formatter = offer
    ? new Intl.NumberFormat(undefined, {
        style: 'currency',
        currency: offer.currency,
      })
    : null
  const money = (n: number) =>
    formatter?.format(
      n / 10 ** (formatter.resolvedOptions().maximumFractionDigits ?? 2)
    )
  return (
    <section className='grid max-w-xl gap-5 rounded-md border bg-card p-5'>
      <h2 className='text-xl font-medium'>Create agent</h2>
      <label className='grid gap-2 text-sm'>
        Gateway
        <select
          className='rounded-md border bg-background p-3'
          disabled={busy || submitted}
          value={selected}
          onChange={(e) => {
            select(e.target.value)
            setOffer(null)
            setError('')
            setRequestId(crypto.randomUUID())
          }}
        >
          <option value=''>New gateway · Recommended</option>
          {missing && (
            <option value={selected} disabled>
              Previous gateway unavailable
            </option>
          )}
          {eligible.map((h) => (
            <option key={key(h)} value={key(h)}>
              Share {h.computerId}
            </option>
          ))}
        </select>
      </label>
      {host && (
        <p className='text-sm'>
          Agents on this computer share capacity, desktop and backups.
        </p>
      )}
      {offer && (
        <dl className='grid gap-2 border-y py-4 text-sm'>
          <div className='flex justify-between'>
            <dt>Due now</dt>
            <dd>{money(offer.amountMinor)}</dd>
          </div>
          <div className='flex justify-between'>
            <dt>Recurring charge</dt>
            <dd>{money(offer.recurringMinor)}</dd>
          </div>
          <dt>Usage terms</dt>
          <dd>{offer.usageTerms}</dd>
        </dl>
      )}
      {error && <p role='alert'>{error}</p>}
      {accepted ? (
        <p role='status'>
          Order accepted. Your agent will appear after verification.
        </p>
      ) : (
        <Button
          disabled={busy || (missing && !submitted)}
          onClick={() => void submit()}
        >
          {busy
            ? 'Checking…'
            : submitted
              ? 'Check order'
              : offer
                ? 'Accept quote'
                : 'Get quote'}
        </Button>
      )}
    </section>
  )
}
