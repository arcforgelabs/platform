import { audit } from '../audit'
import { HttpError } from '../authz'
import type { ConsoleDb } from '../db'
import { json, type Route } from '../routes/context'
import { authorizeStaff } from '../staff'
import { devAccount } from './dev-credit'
import { pilotFor } from './reconcile'
import { billingTransaction } from './store'
import { type Totals, validTotals, walletView } from './wallet-view'

type Settings = {
  accountId: string
  walletId: string
  revision: number
  enabled: boolean
  // Configuration only. A projection never authorizes a charge.
  monthlyLimitE8: number | null
}
type Snapshot = Totals & Pick<Settings, 'accountId' | 'walletId' | 'revision'>
const key = (...parts: (string | number)[]) =>
  JSON.stringify(['wallet', 1, ...parts])
const account = /^c[0-9a-hjkmnp-tv-z]{5}$/
const wallet =
  /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
function scope(s: Pick<Settings, 'accountId' | 'walletId' | 'revision'>) {
  return (
    typeof s.accountId === 'string' &&
    account.test(s.accountId) &&
    typeof s.walletId === 'string' &&
    wallet.test(s.walletId) &&
    Number.isSafeInteger(s.revision) &&
    s.revision > 0
  )
}
function configured(s: Settings, id: string) {
  return (
    scope(s) &&
    s.accountId === id &&
    typeof s.enabled === 'boolean' &&
    (s.monthlyLimitE8 === null ||
      (Number.isSafeInteger(s.monthlyLimitE8) && s.monthlyLimitE8 >= 0))
  )
}

// Protected configuration caller only. Never accept settings from a snapshot.
export async function configureWallet(
  db: ConsoleDb,
  s: Settings,
  actor: string
) {
  const id = s.accountId
  if (!configured(s, id) || !actor.trim() || Object.keys(s).length !== 5)
    throw new Error('Invalid configuration')
  return billingTransaction(
    db,
    id
  )(async (tx) => {
    const prior = await tx.get<Settings>(key('settings', id))
    if (
      prior &&
      (!configured(prior, id) ||
        (prior.enabled && prior.walletId !== s.walletId))
    )
      throw new Error('Wallet conflict')
    if (s.revision !== (prior?.revision ?? 0) + 1)
      throw new Error('Revision conflict')
    // The global record_key constraint prevents assignment to another account.
    if (prior?.walletId !== s.walletId)
      await tx.put(key('owner', s.walletId), id)
    await tx.put(key('settings', id), s)
    await tx.put(key('history', id, s.revision), {
      ...s,
      actor,
      changedAt: Date.now(),
    })
  })
}

function matches(
  s: Snapshot,
  p: Pick<Settings, 'accountId' | 'walletId' | 'revision'>
) {
  return (
    Object.keys(s).length === (s.older === undefined ? 11 : 12) &&
    s.accountId === p.accountId &&
    s.revision === p.revision &&
    s.walletId === p.walletId &&
    validTotals(s, Date.now(), true)
  )
}

export async function publishWallet(
  db: ConsoleDb,
  input: Record<string, unknown>
) {
  const s = input as Snapshot
  if (
    !scope(s) ||
    Object.keys(s).length !== (s.older === undefined ? 11 : 12) ||
    !validTotals(s, Date.now(), true)
  )
    return json({ error: 'Invalid snapshot' }, 400)
  const id = s.accountId
  return billingTransaction(
    db,
    id
  )(async (tx) => {
    const p = await tx.get<Settings>(key('settings', id))
    if (
      !p ||
      !configured(p, id) ||
      !p.enabled ||
      !matches(s, p) ||
      (await tx.get(key('owner', p.walletId))) !== id
    )
      return json({ error: 'Wallet unavailable' }, 409)
    const k = key('snapshot', id)
    const prior = await tx.get<Snapshot>(k)
    if (prior && prior.revision === s.revision && prior.asOf >= s.asOf) {
      if (JSON.stringify(prior) !== JSON.stringify(s))
        return json({ error: 'Snapshot conflict' }, 409)
    } else await tx.put(k, s)
    return json({ asOf: s.asOf, revision: s.revision })
  })
}

// Only after billing.manage on the URL account. Never select by wallet ID alone.
export async function sharedView(
  db: ConsoleDb,
  id: string,
  kind: string,
  range = '30',
  through = Date.now()
) {
  if (!account.test(id)) return null
  const unavailable = () => json({ error: 'Wallet unavailable' }, 503)
  try {
    return await billingTransaction(
      db,
      id
    )(async (tx) => {
      const p = await tx.get<Settings>(key('settings', id))
      if (!p) return null
      if (!configured(p, id) || (await tx.get(key('owner', p.walletId))) !== id)
        return unavailable()
      if (!p.enabled) return null
      if (kind === 'statement') return json({ state: 'wallet', accountId: id })
      const s = await tx.get<Snapshot>(key('snapshot', id))
      if (!s || !matches(s, p)) return unavailable()
      return walletView(s, id, kind, range, through)
    })
  } catch {
    return unavailable()
  }
}

// The writer already knows its independently assigned wallet. Read the current
// revision without returning settings, account membership or a wallet ID.
export async function walletRevision(
  db: ConsoleDb,
  input: Record<string, unknown>
) {
  const { accountId: id, walletId } = input
  const unavailable = () => json({ error: 'Wallet unavailable' }, 409)
  if (
    Object.keys(input).length !== 2 ||
    typeof id !== 'string' ||
    !account.test(id) ||
    typeof walletId !== 'string' ||
    !wallet.test(walletId)
  )
    return unavailable()
  return billingTransaction(
    db,
    id
  )(async (tx) => {
    const p = await tx.get<Settings>(key('settings', id))
    if (
      !p ||
      !configured(p, id) ||
      !p.enabled ||
      p.walletId !== walletId ||
      (await tx.get(key('owner', walletId))) !== id
    )
      return unavailable()
    return json({ revision: p.revision })
  })
}

export const walletSettings: Route = async (request, ctx) => {
  const match =
    /^\/api\/staff\/(high\/)?accounts\/(c[0-9a-hjkmnp-tv-z]{5})\/wallet$/.exec(
      ctx.url.pathname
    )
  if (!match) return null
  const [, high, id] = match
  if (!ctx.dir || !ctx.data || !ctx.staffAccount)
    throw new HttpError(404, 'not found')
  await authorizeStaff(
    ctx.dir,
    ctx.staffAccount,
    ctx.identity,
    high ? 'staff.grants' : 'staff.grants.read'
  )
  if (request.method !== (high ? 'PUT' : 'GET'))
    return json({ error: 'method not allowed' }, 405)
  if ((await ctx.dir.account(id))?.id !== id)
    throw new HttpError(404, 'not found')
  const db = ctx.data.system()
  if (!high) {
    const current = await billingTransaction(
      db,
      id
    )((tx) => tx.get<Settings>(key('settings', id)))
    return json({ settings: current ?? null, enforced: false })
  }
  if (
    pilotFor(id, ctx.checkout?.BILLING_SHADOW) ||
    (id === devAccount &&
      (ctx.checkout?.DEV_CREDIT_DB !== undefined ||
        ctx.checkout?.DEV_CREDIT_SETTINGS !== undefined))
  )
    return json({ error: 'Existing billing configuration' }, 409)
  const input = (await request.json().catch(() => null)) as Settings | null
  if (
    !input ||
    input.accountId !== id ||
    !configured(input, id) ||
    Object.keys(input).length !== 5
  )
    return json({ error: 'Invalid settings' }, 400)
  try {
    await configureWallet(db, input, ctx.identity.uid)
  } catch {
    return json({ error: 'Check current wallet settings' }, 409)
  }
  await audit(ctx, id, 'wallet.settings', String(input.revision))
  return json({ revision: input.revision, enforced: false })
}
