import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import { AccountError, startOrder, useProducts } from '@/lib/accounts-api'
import { ApiError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { readPurchaseIntent } from './purchase-intent'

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
                  className='flex cursor-pointer items-center gap-3 rounded-md border p-3 text-sm has-checked:border-primary'
                >
                  <input
                    type='radio'
                    name='sku'
                    value={p.sku}
                    checked={sku === p.sku}
                    onChange={() => setSku(p.sku)}
                    className='accent-primary'
                  />
                  {p.label}
                </label>
              ))}
            </fieldset>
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
