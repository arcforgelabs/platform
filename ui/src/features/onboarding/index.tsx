import { useLocation } from '@tanstack/react-router'
import { useAccounts, useFirstOrder } from '@/lib/accounts-api'
import { BuyBox } from './buy-box'

// After Stripe: the first payment makes the account and Keycloak emails the
// buyer a link; they become its Owner when they open it.
export function FirstOrder({ order }: { order: string }) {
  const { data, error } = useFirstOrder(order)
  const text = error
    ? 'Could not read the order. Reload the page to try again.'
    : data?.account_id
      ? 'Payment received. Open the link we sent to your email to finish your account.'
      : data?.status === 'failure'
        ? 'The payment did not go through. Nothing was charged.'
        : 'Waiting for the payment to finish.'
  return (
    <main
      id='content'
      className='flex flex-1 items-center justify-center p-4 sm:p-8'
    >
      <div className='flex w-full max-w-sm flex-col gap-4'>
        <h1 className='text-xl font-semibold'>Your first box</h1>
        <p className='text-sm' role='status'>
          {text}
        </p>
      </div>
    </main>
  )
}

// A person with no account yet sees their first box to buy (Stripe returns
// them with ?order=<id>). An account is made on purchase of a box, never on
// its own. A person who came by an invite already has one.
export function AccountGate({ children }: { children: React.ReactNode }) {
  const { data: accounts } = useAccounts()
  const search: Record<string, unknown> = useLocation({
    select: (l) => l.search,
  })
  if (!accounts || accounts.length > 0) return children
  const order = typeof search.order === 'string' ? search.order : null
  return order ? <FirstOrder order={order} /> : <BuyBox />
}
