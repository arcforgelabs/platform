import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, getJson, useMe, type Me } from './api'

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

// pending: Keycloak sent the person a link to confirm they join their new
// account; it is theirs once they open it.
export const createAccount = (name: string) =>
  postJson<AccountSummary & { pending?: boolean }>('/api/accounts', { name })

export type Product = { sku: string; label: string }

export function useProducts(account: string) {
  return useQuery({
    queryKey: ['products', account],
    queryFn: async () =>
      (
        await getJson<{ products: Product[] }>(
          `/api/accounts/${encodeURIComponent(account)}/orders`
        )
      ).products,
  })
}

// The order names its account and the buyer (the Owner). The answer is
// Stripe's hosted checkout page.
export const startOrder = (
  account: string,
  order: { sku: string; agent_name: string }
) =>
  postJson<{ order_id: string; url: string }>(
    `/api/accounts/${encodeURIComponent(account)}/orders`,
    order
  )

export function useCreateAccount() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createAccount,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  })
}
