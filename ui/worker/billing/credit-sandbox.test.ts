import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import Stripe from 'stripe'
import { expect, it, vi } from 'vitest'
import { creditSandbox } from './credit-sandbox'

it.each([500, 0])(
  'credits face value once with %i cents tax',
  async (tax) => {
    const mf = new Miniflare(
      convertV4MiniflareOptions({
        workers: [
          {
            name: 'proof',
            modules: true,
            script: 'export default {fetch(){return new Response("")}}',
            d1Databases: { DB: 'proof' },
          },
        ],
      })
    )
    try {
      const db = (await mf.getD1Database(
        'DB',
        'proof'
      )) as unknown as D1Database & {
        alterTestSchema?: (sql: string) => Promise<unknown>
      }
      const schema = (name: string) =>
        readFileSync(import.meta.dirname + '/' + name, 'utf8').replace(
          /^--.*$/gm,
          ''
        )
      const run = schema('credit-sandbox.sql')
      if (db.alterTestSchema)
        await db.alterTestSchema(
          run.replace('ON credit_topups', 'ON console.credit_topups')
        )
      else
        await db.batch(
          (schema('../migrations/0004_credit_topups.sql') + run)
            .split(';')
            .filter((s) => s.trim())
            .map((s) => db.prepare(s))
        )
      const b = {
        storage: { CHECKOUT_DB: db },
        origin: 'https://credits.example',
        stripeKey: 'sk_test_synthetic',
        signingSecret: 'whsec_synthetic',
        metronomeSandboxKey: 'synthetic',
        accountId: 'c00001',
        stripeAccount: 'acct_test',
        priceId: 'price_test',
        creditProductId: 'b846d824-874b-4071-93c5-d276fc168314',
      }
      const receiver = creditSandbox(b)
      let wrongTotal = false,
        wrongPrice = false
      let lookups = 0,
        card = 'wrong',
        paid = false,
        starts = 0,
        edits = 0,
        topup = ''
      const session = () => ({
        id: 'cs_test_one',
        object: 'checkout.session',
        mode: 'payment',
        livemode: false,
        metadata: { topup_id: topup, account_id: b.accountId },
        client_reference_id: topup,
        currency: 'aud',
        payment_status: paid ? 'paid' : 'unpaid',
        status: 'complete',
        automatic_tax: { enabled: true, status: 'complete' },
        amount_subtotal: 5000,
        amount_total: 5000 + tax + (wrongTotal ? 1 : 0),
        total_details: {
          amount_tax: tax,
          amount_discount: 0,
          amount_shipping: 0,
        },
        line_items: {
          has_more: false,
          data: [
            {
              quantity: 1,
              amount_subtotal: 5000,
              amount_total: 5000 + tax,
              price: {
                id: wrongPrice ? 'price_other' : b.priceId,
                tax_behavior: 'exclusive',
              },
            },
          ],
        },
      })
      vi.stubGlobal(
        'fetch',
        async (url: RequestInfo | URL, init?: RequestInit) => {
          const path = new URL(
            typeof url === 'string' || url instanceof URL ? url : url.url
          ).pathname
          switch (path) {
            case '/v1/account':
              return Response.json({ id: b.stripeAccount })
            case '/v1/contract-pricing/rate-cards/get':
              lookups++
              return Response.json({ data: { id: card } })
            case '/v1/customers':
              return Response.json({
                data: init?.method === 'POST' ? { id: 'customer' } : [],
              })
            case '/v1/prices/price_test':
              return Response.json({
                id: b.priceId,
                active: true,
                type: 'one_time',
                currency: 'aud',
                unit_amount: 5000,
                livemode: false,
                tax_behavior: 'exclusive',
              })
            case '/v1/checkout/sessions':
              starts++
              return Response.json({
                id: 'cs_test_one',
                livemode: false,
                url: 'https://checkout.stripe.com/test',
              })
            case '/v1/checkout/sessions/cs_test_one':
              return Response.json(session())
            case '/v1/contracts/create':
              return Response.json({ data: { id: 'contract' } })
            case '/v2/contracts/edit': {
              edits++
              const edit = JSON.parse(String(init?.body))
              expect(edit.uniqueness_key).toBe('topup-' + topup)
              expect(
                edit.add_commits[0].access_schedule.schedule_items[0].amount
              ).toBe(50)
              expect(edit.add_commits[0].invoice_schedule).toBeUndefined()
              return Response.json({
                data: { edit: { add_commits: [{ id: 'commit' }] } },
              })
            }
            default:
              throw new Error(path)
          }
        }
      )
      await expect(
        creditSandbox({ ...b, stripeKey: 'rk_live_fake' }).start()
      ).rejects.toThrow()
      await expect(receiver.start()).rejects.toThrow()
      expect(lookups).toBe(1)
      card = 'cdf72c4a-ffd1-436c-8450-280717703301'
      topup = (await receiver.start()).topup_id
      await expect(receiver.start()).rejects.toThrow()
      expect(starts).toBe(1)
      async function send(
        type: string,
        livemode = false,
        secret = b.signingSecret
      ) {
        const payload = JSON.stringify({
          object: 'event',
          id: 'evt_' + type,
          type,
          livemode,
          data: { object: session() },
        })
        const signature = await Stripe.webhooks.generateTestHeaderStringAsync({
          secret,
          payload,
        })
        return (
          await receiver.fetch(
            new Request(b.origin + '/stripe/credits/sandbox', {
              method: 'POST',
              headers: { 'stripe-signature': signature },
              body: payload,
            })
          )
        ).status
      }
      const complete = 'checkout.session.completed'
      expect(
        (await receiver.fetch(new Request(b.origin + '/webhooks/stripe')))
          .status
      ).toBe(404)
      expect(await send(complete, true)).toBe(400)
      expect(await send(complete, false, 'wrong')).toBe(400)
      expect(await send('invoice.paid')).toBe(400)
      expect(await send(complete)).toBe(204)
      expect(await send('checkout.session.async_payment_failed')).toBe(204)
      expect(edits).toBe(0)
      paid = true
      const success = 'checkout.session.async_payment_succeeded'
      wrongTotal = true
      expect(await send(success)).toBe(503)
      wrongTotal = false
      wrongPrice = true
      expect(await send(success)).toBe(503)
      wrongPrice = false
      expect(edits).toBe(0)
      expect(await send(success)).toBe(204)
      expect(await send(success)).toBe(204)
      expect(edits).toBe(1)
      expect(
        await db
          .prepare('SELECT commit_id, commit_cents FROM credit_topups')
          .first()
      ).toEqual({ commit_id: 'commit', commit_cents: 5000 })
    } finally {
      vi.unstubAllGlobals()
      await mf.dispose()
    }
  },
  60000
)
