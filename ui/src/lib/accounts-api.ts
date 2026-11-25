import { useQuery } from '@tanstack/react-query'
import { ApiError, demo, getJson, useMe, type Me } from './api'

// Accounts (account model Part 1). /api/me lists the person's accounts with
// their live role; the field is absent while the Worker has no directory.
export type AccountSummary = NonNullable<Me['accounts']>[number]

export function useAccounts() {
  const { data, ...rest } = useMe()
  return { ...rest, data: data?.accounts }
}

export class AccountError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message)
  }
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { accept: 'application/json', 'content-type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as { error?: string }
    if (data.error) throw new AccountError(res.status, data.error)
    throw new ApiError(res.status)
  }
  return (await res.json()) as T
}

// The plan list (worker/checkout.ts Offer): the monthly price before GST, the
// GST the Checkout adds, the AI spend limit, and whether cancel is open.
export type Product = {
  sku: string
  label: string
  price_aud_month?: number
  gst_percent?: number
  summary?: string
  ai_allowance?: boolean
  gst_australia_only?: boolean
  cancel_anytime?: boolean
  on_sale?: boolean
}

// No account: a first box, whose account is made when it is paid. An
// account is never made on its own (Samuel, 11 Nov 2026).
const ordersPath = (account?: string) =>
  account
    ? `/api/accounts/${encodeURIComponent(account)}/orders`
    : '/api/orders'

export function useProducts(account?: string) {
  return useQuery({
    queryKey: ['products', account ?? null],
    queryFn: async () =>
      (await getJson<{ products: Product[] }>(ordersPath(account))).products,
  })
}

// The order names its account (or, for a first box, the new account's name)
// and the buyer. The Worker names the agent. Admission returns a durable
// reference, not a payment effect.
export const startOrder = (
  account: string | undefined,
  order: {
    sku: string
    account_name?: string
    request_id: string
  }
) => postJson<{ order_id: string }>(ordersPath(account), order)

export type FirstOrder = {
  status: string
  account_id?: string | null
  purchase_account?: string | null
}

// After Stripe, until the first payment lands and the account is made.
export function useFirstOrder(order: string) {
  return useQuery({
    queryKey: ['order', order],
    queryFn: () =>
      getJson<FirstOrder>(`/api/orders/${encodeURIComponent(order)}`),
    refetchInterval: (q) =>
      q.state.data?.account_id || q.state.data?.status === 'failure'
        ? false
        : 5000,
  })
}

export type CheckoutSession =
  | { state: 'embedded'; client_secret: string; publishable_key: string }
  | { state: 'hosted'; url: string }
  | { state: 'complete' | 'expired' }
export const resumeOrder = (order: string, account?: string) =>
  postJson<CheckoutSession>(
    ordersPath(account) + '/' + encodeURIComponent(order) + '/session',
    {}
  )
export function usePurchaseStatus(order: string, account?: string) {
  return useQuery({
    queryKey: ['purchase-status', order, account],
    queryFn: () =>
      getJson<{ status: string; setup: string; account_id?: string | null }>(
        ordersPath(account) + '/' + encodeURIComponent(order)
      ),
    refetchInterval: 5000,
  })
}

// An empty organisation (worker/routes/accounts.ts POST /api/accounts). The
// creator becomes its Owner after the email link, so it shows on /api/me
// only then. Demo: nothing is sent.
export type NewAccount = { id: string; name: string; pending: boolean }
export async function createAccount(name: string): Promise<NewAccount> {
  if (demo) return { id: 'cdemo1', name: name.trim(), pending: true }
  return postJson<NewAccount>('/api/accounts', { name })
}
