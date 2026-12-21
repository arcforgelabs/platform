import Stripe from 'stripe'
import { keyMode, type CheckoutEnv } from '../checkout'
import type { ConsoleDb } from '../db'
import { idOf, pilotFor } from './reconcile'
import { storedBilling } from './store'

type Inputs = Parameters<typeof storedBilling>[3]

// Shared server-side constructor for Gateways and a dedicated sandbox event
// receiver. The caller supplies fresh owner, placement and pricing decisions.
// No route registration or fall-through to checkout_orders: the legacy runner
// must never consume the same order as the new Gateways adapter.
export function stripeSandbox(
  db: ConsoleDb,
  env: CheckoutEnv,
  accountId: string,
  inputs: Omit<Inputs, 'settledInvoice' | 'webhookSecret'>
) {
  const pilot = pilotFor(accountId, env.BILLING_SHADOW)
  if (
    !pilot ||
    pilot.live ||
    keyMode(env.STRIPE_SECRET_KEY) !== false ||
    !env.STRIPE_WEBHOOK_SECRET
  )
    throw new Error('unavailable')
  const stripe = new Stripe(env.STRIPE_SECRET_KEY!, {
    httpClient: Stripe.createFetchHttpClient(),
    maxNetworkRetries: 0,
    timeout: 10000,
  })
  return storedBilling(db, accountId, env.BILLING_SHADOW, {
    ...inputs,
    webhookSecret: env.STRIPE_WEBHOOK_SECRET,
    async settledInvoice(id) {
      const invoice = await stripe.invoices.retrieve(id)
      if (
        invoice.id !== id ||
        invoice.livemode !== false ||
        idOf(invoice.customer) !== pilot.customer ||
        invoice.metadata?.account_id !== accountId ||
        invoice.status !== 'paid'
      )
        return null
      const payments = await stripe.invoicePayments.list({
        invoice: id,
        limit: 2,
        expand: ['data.payment.payment_intent'],
      })
      if (payments.has_more || payments.data.length !== 1) return null
      const intent = payments.data[0].payment.payment_intent
      if (
        !intent ||
        typeof intent === 'string' ||
        intent.livemode !== false ||
        idOf(intent.customer) !== pilot.customer
      )
        return null
      const chargeId = idOf(intent.latest_charge)
      if (!chargeId) return null
      const charge = await stripe.charges.retrieve(chargeId)
      if (
        charge.id !== chargeId ||
        charge.livemode !== false ||
        charge.amount_refunded !== 0 ||
        charge.disputed ||
        idOf(charge.customer) !== pilot.customer ||
        idOf(charge.payment_intent) !== intent.id
      )
        return null
      // Refuse an in-flight refund even before amount_refunded has changed.
      const refunds = await stripe.refunds.list({ charge: charge.id, limit: 1 })
      if (refunds.has_more || refunds.data.length) return null
      intent.latest_charge = charge
      return { ...invoice, payments }
    },
  })
}
