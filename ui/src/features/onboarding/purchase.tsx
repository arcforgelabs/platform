import { useEffect, useRef, useState } from 'react'
import { Link } from '@tanstack/react-router'
import type { StripeEmbeddedCheckout } from '@stripe/stripe-js'
import { loadStripe } from '@stripe/stripe-js/pure'
import { Check, LoaderCircle } from 'lucide-react'
import {
  AccountError,
  resumeOrder,
  usePurchaseStatus,
} from '@/lib/accounts-api'
import { Button } from '@/components/ui/button'
import { AgentSetup } from './agent-setup'
import { readPurchaseIntent, readPurchaseSelection } from './purchase-intent'

// No Query cache, storage, URL or telemetry receives a client secret. The
// authenticated POST is the only source; a callback never confirms payment.
export function Purchase({
  order,
  account,
}: {
  order: string
  account?: string
}) {
  const status = usePurchaseStatus(order, account)
  const [submittedName] = useState(
    () => readPurchaseSelection(account, order)?.agentName
  )
  const { refetch } = status
  useEffect(() => {
    // Only server-confirmed payment finishes this intent. Stripe completion,
    // pending/failure and a different order's page must retain it for recovery.
    if (
      status.data?.status === 'confirmed' &&
      readPurchaseIntent()?.order_id === order
    )
      sessionStorage.removeItem('purchase-intent')
  }, [status.data?.status, order])
  const mount = useRef<HTMLDivElement>(null)
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState('')
  const [state, setState] = useState('loading')
  const [hosted, setHosted] = useState('')
  useEffect(() => {
    let disposed = false
    let page: StripeEmbeddedCheckout | undefined
    let completed = false
    async function open() {
      try {
        const session = await resumeOrder(order, account)
        if (disposed) return
        setState(session.state)
        if (session.state === 'hosted') {
          // Stripe's own payment page (Samuel, 17 Nov 2026). Stripe sends
          // the buyer back to this order page when the payment is done.
          setHosted(session.url)
          window.location.assign(session.url)
          return
        }
        if (session.state !== 'embedded') {
          void refetch()
          return
        }
        const stripe = await loadStripe(session.publishable_key)
        if (disposed) return
        if (!stripe) throw new Error('Stripe.js unavailable')
        page = await stripe.createEmbeddedCheckoutPage({
          fetchClientSecret: async () => session.client_secret,
          onComplete: () => {
            if (disposed) return
            completed = true
            page?.destroy()
            page = undefined
            setState('complete')
            void refetch()
          },
        })
        if (disposed || completed) {
          page.destroy()
          return
        }
        if (mount.current) page.mount(mount.current)
      } catch (e) {
        if (!disposed)
          setError(
            e instanceof AccountError
              ? e.message
              : 'Couldn’t load payment. Resume this order to try again.'
          )
      }
    }
    void open()
    return () => {
      disposed = true
      page?.destroy()
    }
  }, [order, account, attempt, refetch])
  const payment =
    status.data?.status === 'confirmed'
      ? 'Payment confirmed.'
      : status.data?.status === 'failure'
        ? 'Payment needs attention. Check this order before you pay again.'
        : 'Payment not confirmed yet.'
  const setup =
    status.data?.setup === 'ready'
      ? 'Your agent is ready.'
      : status.data?.setup === 'in_progress'
        ? 'We’re setting up your agent.'
        : status.data?.setup === 'stopped'
          ? 'Setup stopped. Send your order number to support.'
          : 'Waiting to start setup.'
  return (
    <AgentSetup
      step='Pay'
      title={state === 'hosted' ? 'Opening Stripe…' : 'Your order'}
      name={status.data?.agent_name ?? submittedName}
      cardStatus={
        status.data?.setup === 'in_progress'
          ? 'Setting up'
          : status.data?.setup === 'ready'
            ? 'Setup done'
            : status.data?.setup === 'stopped'
              ? 'Setup stopped'
              : undefined
      }
      footer={<div ref={mount} className='mt-4 min-w-0' />}
    >
      <div className='flex flex-col items-start gap-4 text-sm'>
        <div role='status' className='flex flex-col gap-2'>
          <p className='flex items-center gap-2 font-medium'>
            {status.data?.status === 'confirmed' && (
              <Check aria-hidden className='size-4 text-primary' />
            )}
            {payment}
          </p>
          <p className='flex items-center gap-2 text-muted-foreground'>
            {status.data?.setup === 'in_progress' && (
              <LoaderCircle
                aria-hidden
                className='size-4 motion-safe:animate-spin'
              />
            )}
            {setup}
          </p>
        </div>
        {status.error && (
          <p role='alert'>Couldn’t check payment. Reload this page.</p>
        )}
        {status.data?.account_id && !account && (
          <p>Check your email for a link to finish setup.</p>
        )}
        {state === 'expired' && (
          <p>This checkout expired. Ask support before you pay again.</p>
        )}
        {state === 'loading' && !error && <p>Loading payment…</p>}
        {state === 'embedded' && (
          <p>Check your plan, discount and tax before you pay.</p>
        )}
        {hosted && (
          <a
            href={hosted}
            referrerPolicy='no-referrer'
            className='text-primary underline underline-offset-2'
          >
            Open Stripe
          </a>
        )}
        {error && (
          <>
            <p role='alert' className='text-destructive'>
              {error}
            </p>
            <Button
              onClick={() => {
                setError('')
                setState('loading')
                setHosted('')
                setAttempt((a) => a + 1)
              }}
            >
              Resume order
            </Button>
          </>
        )}
        {account && status.data?.status === 'confirmed' && (
          <Button
            asChild
            variant={status.data.setup === 'ready' ? 'default' : 'outline'}
          >
            <Link to='/agents'>Go to Agents</Link>
          </Button>
        )}
        <p className='text-xs break-all text-muted-foreground'>Order {order}</p>
      </div>
    </AgentSetup>
  )
}
