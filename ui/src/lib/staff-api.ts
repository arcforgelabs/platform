import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, sendJson } from './api'

// Staff: build a box for a purchase made outside the console checkout
// (worker/routes/adoptions.ts). The result is a normal order, which the
// order runner builds and the customer then manages in their console.
export type Adoption = {
  order_id: string
  account_id: string
  sku: string
  agent_name: string
  owner_joined: number
  paid_at: number | null
  subscription_id: string
  state: string | null
  box_id: string | null
}

export type AdoptInput = {
  subscription_id: string
  sku: string
  agent_name: string
} & ({ email: string; account_name: string } | { account_id: string })

export type Adopted = {
  order_id: string
  account_id: string
  stripe: {
    subscription: { id: string; metadata: { order_id: string } }
    price: { id: string; metadata: { sku: string } }
  }
}

// A staff big action goes through the step-up path (worker/staff.ts). The
// Worker answers 403 "step-up needed" until the person opens this address,
// signs in again with a security key, and comes back to the page. The
// step-up then lasts 15 minutes.
export const STEP_UP_NEEDED = 'step-up needed'
export const stepUpHref = (back: string) =>
  `/api/staff/high/ready?to=${encodeURIComponent(back)}`

export function useAdoptions() {
  return useQuery({
    queryKey: ['adoptions'],
    queryFn: async () =>
      (await getJson<{ adoptions: Adoption[] }>('/api/staff/adoptions'))
        .adoptions,
  })
}

export function useAdopt() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (input: AdoptInput) =>
      sendJson<Adopted>('POST', '/api/staff/high/adoptions', input),
    onSuccess: () => client.invalidateQueries({ queryKey: ['adoptions'] }),
  })
}
