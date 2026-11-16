import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import {
  AccountError,
  type Product,
  startOrder,
  useProducts,
} from '@/lib/accounts-api'
import { ApiError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { readPurchaseIntent } from './purchase-intent'

// A$ with cents only when there are cents: A$865, A$951.50.
function aud(v: number) {
  return (
    'A$' +
    v.toLocaleString('en-AU', {
      minimumFractionDigits: Number.isInteger(v) ? 0 : 2,
      maximumFractionDigits: 2,
    })
  )
}

// The price line of one plan: the amount before GST, and the total the
// payment summary will show (Samuel, 16 Nov 2026: put the offer and the
// spend in front of the buyer, fairly).
function priceLine(p: Product) {
  if (p.price_aud_month == null) return ''
  const gst = p.gst_percent ?? 0
  if (!gst) return `${aud(p.price_aud_month)} a month`
  const total = Math.round(p.price_aud_month * (100 + gst)) / 100
  if (p.gst_australia_only)
    return `${aud(p.price_aud_month)} a month + GST in Australia (${aud(total)} a month in total). No GST outside Australia.`
  return `${aud(p.price_aud_month)} a month + GST (${aud(total)} a month in total)`
}

// The Owner buys a box for one account. With no account, this is the first
// box, and the person names the account too: the account is made when the
// first payment lands (an account is never made on its own). Payment stays
// inside the console; the order names the account and the buyer.
export function BuyBox({ account }: { account?: string }) {
  const navigate = useNavigate()
  const products = useProducts(account)
  const [sku, setSku] = useState('')
  const [agent, setAgent] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function pay(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      // Store only the purchase intent/UUID, never a Stripe client secret.
      // A lost admission response and a reload reuse this same request.
      const selection = JSON.stringify([
        account ?? null,
        sku,
        agent.trim(),
        account ? null : name.trim(),
      ])
      const saved = readPurchaseIntent()
      const intent =
        saved?.selection === selection
          ? saved
          : { selection, request: crypto.randomUUID() }
      sessionStorage.setItem('purchase-intent', JSON.stringify(intent))
      const { order_id } = intent.order_id
        ? { order_id: intent.order_id }
        : await startOrder(account, {
            sku,
            agent_name: agent,
            ...(!account ? { account_name: name } : {}),
            request_id: intent.request,
          })
      // Acknowledged admission survives a failed navigation. Do not replace a
      // different purchase started while this response was in flight.
      if (readPurchaseIntent()?.request === intent.request)
        sessionStorage.setItem(
          'purchase-intent',
          JSON.stringify({ ...intent, order_id })
        )
      await navigate({
        to: '/purchase/$order',
        params: { order: order_id },
        search: { account },
      })
    } catch (err) {
      setError(
        err instanceof AccountError
          ? err.message
          : 'Could not start the payment. Try again.'
      )
      setBusy(false)
    }
  }

  const list = products.data ?? []
  const priced = list.some((p) => p.price_aud_month != null)
  const cancel = list.some((p) => p.cancel_anytime)
  const notConnected =
    products.error instanceof ApiError && products.error.status === 404

  return (
    <main id='content' className='flex flex-1 justify-center p-4 sm:p-8'>
      <form className='flex w-full max-w-sm flex-col gap-4' onSubmit={pay}>
        <h1 className='text-xl font-semibold'>Create an agent</h1>
        {notConnected ? (
          <p className='text-sm text-muted-foreground'>
            Buying is not connected yet.
          </p>
        ) : products.error ? (
          <p className='text-sm text-destructive' role='alert'>
            {products.error instanceof ApiError && products.error.status === 403
              ? 'Only the account owner can buy a box.'
              : 'Could not load the plans. Try again.'}
          </p>
        ) : (
          <>
            <fieldset className='flex flex-col gap-2'>
              <legend className='mb-2 text-sm font-medium'>Plan</legend>
              {list.map((p) => (
                <label
                  key={p.sku}
                  className='flex cursor-pointer items-start gap-3 rounded-md border p-3 text-sm has-checked:border-primary has-disabled:cursor-not-allowed has-disabled:opacity-60'
                >
                  <input
                    type='radio'
                    name='sku'
                    value={p.sku}
                    checked={sku === p.sku}
                    disabled={p.on_sale === false}
                    onChange={() => setSku(p.sku)}
                    aria-labelledby={`plan-${p.sku}`}
                    aria-describedby={`plan-${p.sku}-terms`}
                    className='mt-1 accent-primary'
                  />
                  <span className='flex flex-col gap-1'>
                    <span id={`plan-${p.sku}`} className='font-medium'>
                      {p.label}
                    </span>
                    <span
                      id={`plan-${p.sku}-terms`}
                      className='text-muted-foreground'
                    >
                      {p.summary && <span className='block'>{p.summary}</span>}
                      {p.on_sale === false && (
                        <span className='block'>Not on sale yet.</span>
                      )}
                      {priceLine(p)}
                      {p.ai_allowance && (
                        <span className='block'>
                          Includes a monthly AI allowance. AI use stops when it
                          is used up. The console shows how much you used, as a
                          percentage.
                        </span>
                      )}
                    </span>
                  </span>
                </label>
              ))}
            </fieldset>
            {priced && (
              <p className='text-sm text-muted-foreground'>
                Billed each month until you cancel. The payment summary shows
                any discount before you pay.
                {cancel &&
                  ' You can cancel any time in Billing. The plan stops at the end of the paid month.'}
              </p>
            )}
            {!account && (
              <div className='flex flex-col gap-2'>
                <Label htmlFor='account-name'>Account name</Label>
                <Input
                  id='account-name'
                  value={name}
                  maxLength={60}
                  required
                  placeholder='Your company or your name'
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
            )}
            <div className='flex flex-col gap-2'>
              <Label htmlFor='agent-name'>Agent name</Label>
              <Input
                id='agent-name'
                value={agent}
                maxLength={40}
                required
                onChange={(e) => setAgent(e.target.value)}
              />
            </div>
            {error && (
              <p className='text-sm text-destructive' role='alert'>
                {error}
              </p>
            )}
            <Button
              type='submit'
              disabled={
                busy || !sku || !agent.trim() || (!account && !name.trim())
              }
            >
              Continue to payment
            </Button>
          </>
        )}
      </form>
    </main>
  )
}
