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

// With no step-up session yet, Cloudflare Access itself answers a step-up
// call with a redirect to its sign-in page on another origin, so fetch fails
// with no answer to read. That too means "step-up needed".
export async function sendHigh<T>(
  method: 'POST' | 'PUT' | 'DELETE',
  path: string,
  body: unknown
) {
  try {
    return await sendJson<T>(method, path, body)
  } catch (e) {
    // The app's TypeScript library has no Error cause; the failed fetch
    // carries nothing to keep.
    // eslint-disable-next-line preserve-caught-error
    if (e instanceof TypeError) throw new Error(STEP_UP_NEEDED)
    throw e
  }
}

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
      sendHigh<Adopted>('POST', '/api/staff/high/adoptions', input),
    onSuccess: () => client.invalidateQueries({ queryKey: ['adoptions'] }),
  })
}

// Citadel account search and the account card (worker/routes/staff-accounts.ts).
// Both only read; Admin and Support may use them.
export type StaffAccountRef = { id: string; name: string }
export type StaffSearch = { accounts: StaffAccountRef[]; complete: boolean }
export type StaffAccount = {
  account: StaffAccountRef
  members: { uid: string; email: string; name: string; role: string }[]
  invitations: { id: string; email: string; sentAt?: string }[]
  boxes: {
    id: string
    label: string
    hostname: string
    status: string | null
    version: string | null
  }[]
  orders: {
    id: string
    sku: string
    agent_name: string | null
    origin: string
    created_at: number
    paid_at: number | null
  }[]
  activity: { actor_uid: string; action: string; target: string; at: number }[]
}

export function useAccountSearch(q: string) {
  return useQuery({
    queryKey: ['staff-search', q],
    enabled: q.length >= 2,
    queryFn: () =>
      getJson<StaffSearch>(`/api/staff/accounts?q=${encodeURIComponent(q)}`),
  })
}

export function useStaffAccount(id: string | null) {
  return useQuery({
    queryKey: ['staff-account', id],
    enabled: !!id,
    queryFn: () => getJson<StaffAccount>(`/api/staff/accounts/${id}`),
  })
}

// Citadel people actions (worker/routes/staff-people.ts). Invites are small
// actions; a role change and the Support list need the step-up.
export function useStaffPeople(accountId: string) {
  const client = useQueryClient()
  const done = () =>
    client.invalidateQueries({ queryKey: ['staff-account', accountId] })
  const base = `/api/staff/accounts/${accountId}`
  return {
    invite: useMutation({
      mutationFn: (email: string) =>
        sendJson('POST', `${base}/invites`, { email }),
      onSuccess: done,
    }),
    resend: useMutation({
      mutationFn: (inviteId: string) =>
        sendJson('POST', `${base}/invites/${inviteId}/resend`, {}),
      onSuccess: done,
    }),
    setRole: useMutation({
      mutationFn: (v: { uid: string; role: string }) =>
        sendHigh(
          'PUT',
          `/api/staff/high/accounts/${accountId}/members/${v.uid}/role`,
          { role: v.role }
        ),
      onSuccess: done,
    }),
  }
}

export type StaffPerson = {
  uid: string
  name: string
  email: string
  admin: boolean
  support: boolean
}

export function useSupportList() {
  return useQuery({
    queryKey: ['staff-support'],
    queryFn: async () =>
      (await getJson<{ staff: StaffPerson[] }>('/api/staff/support')).staff,
  })
}

export function useSetSupport() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (v: { uid: string; on: boolean }) =>
      sendHigh(v.on ? 'PUT' : 'DELETE', `/api/staff/high/support/${v.uid}`, {}),
    onSuccess: () => client.invalidateQueries({ queryKey: ['staff-support'] }),
  })
}
