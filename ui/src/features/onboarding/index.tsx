import { Link, useLocation } from '@tanstack/react-router'
import { useAccounts, useFirstOrder } from '@/lib/accounts-api'
import { AgentSetup } from './agent-setup'
import { BuyBox } from './buy-box'

// After Stripe: the first payment makes the account and Keycloak emails the
// buyer a link; they become its Owner when they open it.
export function FirstOrder({ order }: { order: string }) {
  const { data, error } = useFirstOrder(order)
  const text = error
    ? 'Couldn’t check your order. Reload this page.'
    : data?.account_id && ['confirmed', 'paid'].includes(data.status)
      ? data.purchase_account
        ? 'Payment confirmed. Open your order to check setup.'
        : 'Payment confirmed. Check your email for a link to finish setup.'
      : data?.status === 'failure'
        ? 'Payment needs attention. Check this order before you pay again.'
        : 'Waiting for payment.'
  return (
    <AgentSetup step='Pay' title='Your order' name={data?.agent_name}>
      <div className='flex flex-col gap-4'>
        <p className='text-sm' role='status'>
          {text}
        </p>
        <Link
          to='/purchase/$order'
          params={{ order }}
          search={{ account: data?.purchase_account ?? undefined }}
        >
          Open order
        </Link>
      </div>
    </AgentSetup>
  )
}

// A person with no account yet sees their first box to buy (Stripe returns
// them with ?order=<id>). An account is made on purchase of a box, never on
// its own. A person who came by an invite already has one.
export function AccountGate({ children }: { children: React.ReactNode }) {
  const { data: accounts } = useAccounts()
  const pathname = useLocation({ select: (l) => l.pathname })
  const search: Record<string, unknown> = useLocation({
    select: (l) => l.search,
  })
  if (pathname.startsWith('/purchase/') || pathname === '/create-agent')
    return children
  const order = typeof search.order === 'string' ? search.order : null
  if (order) return <FirstOrder order={order} />
  if (!accounts || accounts.length > 0) return children
  return <BuyBox />
}
