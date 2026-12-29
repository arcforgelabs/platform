import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import Stripe from 'stripe'
import { expect, it, vi } from 'vitest'
import { consoleData } from '../data'
import { beginPayg, receivePayg } from './payg-sandbox'

it('admits one Owner payment and reconciles a lost Metronome edit without double credit', async () => {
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
    const sql = (file: string) =>
      readFileSync(import.meta.dirname + '/' + file, 'utf8').replace(
        /^--.*$/gm,
        ''
      )
    const index = sql('credit-sandbox.sql')
    if (db.alterTestSchema)
      await db.alterTestSchema(
        index.replace(' credit_topups', ' console.credit_topups')
      )
    else
      await db.batch(
        (sql('../migrations/0004_credit_topups.sql') + index)
          .split(';')
          .filter((x) => x.trim())
          .map((s) => db.prepare(s))
      )
    const b = {
      trialStore: consoleData({ CHECKOUT_DB: db })!.system(),
      account: 'c00001',
      uid: 'owner',
      origin: 'https://platform.arcforge.au',
      stripeAccount: 'acct_test',
      stripeKey: 'sk_test_synthetic',
      signingSecret: 'whsec_synthetic',
      metronomeSandboxKey: 'synthetic',
      price: 'price_test',
      order: 'a4123123-1234-4321-9321-100000000000',
      start: Date.now(),
      expires: Date.now() + 3300000,
    }
    const metadata = { topup_id: b.order, account_id: b.account }
    const hint = {
      id: 'cs_test_one',
      mode: 'payment',
      object: 'checkout.session',
      livemode: false,
      metadata,
      client_reference_id: b.order,
    }
    const charge = {
      payment_intent: 'pi_test',
      livemode: false,
      paid: true,
      captured: true,
      amount_captured: 2000,
      currency: 'aud',
      refunded: false,
      amount_refunded: 0,
      disputed: false,
    }
    const session = {
      ...hint,
      status: 'complete',
      payment_status: 'paid',
      currency: 'aud',
      amount_total: 2000,
      amount_subtotal: 2000,
      automatic_tax: { enabled: true, status: 'complete' },
      total_details: {
        amount_tax: 182,
        amount_discount: 0,
        amount_shipping: 0,
      },
      line_items: {
        has_more: false,
        data: [
          {
            quantity: 1,
            amount_total: 2000,
            amount_tax: 182,
            price: {
              id: b.price,
              tax_behavior: 'inclusive',
              unit_amount: 2000,
              currency: 'aud',
            },
          },
        ],
      },
      payment_intent: {
        metadata,
        id: 'pi_test',
        status: 'succeeded',
        livemode: false,
        amount_received: 2000,
        currency: 'aud',
        latest_charge: charge,
      },
    }
    let starts = 0,
      edits = 0
    const keys = new Set<string>()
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
            return Response.json({
              data: { id: 'cdf72c4a-ffd1-436c-8450-280717703301' },
            })
          case '/v1/prices/price_test':
            return Response.json({
              ...session.line_items.data[0].price,
              type: 'one_time',
              livemode: false,
              active: true,
            })
          case '/v1/customers':
            return Response.json({
              data: init?.method === 'POST' ? { id: 'customer' } : [],
              next_page: null,
            })
          case '/v1/checkout/sessions': {
            const f = new URLSearchParams(String(init?.body))
            expect(f.get('mode')).toBe('payment')
            expect(f.get('line_items[0][price]')).toBe(b.price)
            expect(f.get('allowed_payment_method_types[0]')).toBe('card')
            expect(f.get('expires_at')).toBe(
              String(Math.floor(b.expires / 1000) - 900)
            )
            expect(new Headers(init?.headers).get('idempotency-key')).toBe(
              'payg-' + b.order
            )
            if (++starts === 1) throw Error('Lost Checkout response')
            return Response.json({
              ...hint,
              url: 'https://checkout.stripe.com/test',
            })
          }
          case '/v1/checkout/sessions/cs_test_one':
            return Response.json(session)
          case '/v2/contracts/list':
            return Response.json({ data: [] })
          case '/v1/contracts/create':
            return Response.json({ data: { id: 'contract' } })
          case '/v2/contracts/edit': {
            const edit = JSON.parse(String(init?.body))
            expect(
              edit.add_commits[0].access_schedule.schedule_items[0].amount
            ).toBe(18.18)
            expect(edit.add_commits[0].invoice_schedule).toBeUndefined()
            keys.add(edit.uniqueness_key)
            if (++edits === 1) throw Error('Lost reply')
            return Response.json({}, { status: 409 })
          }
          case '/v2/contracts/get':
            return Response.json({
              data: { commits: [{ name: 'Top-up ' + b.order, id: 'commit' }] },
            })
          default:
            throw Error(path)
        }
      }
    )
    await expect(beginPayg(b, { ...b, uid: 'other' })).rejects.toThrow()
    await expect(
      beginPayg({ ...b, expires: Date.now() - 1 }, b)
    ).rejects.toThrow()
    await expect(
      beginPayg({ ...b, stripeKey: 'sk_live_synthetic' }, b)
    ).rejects.toThrow()
    await expect(beginPayg(b, b)).rejects.toThrow()
    await expect(
      beginPayg({ ...b, expires: b.expires + 1 }, b)
    ).rejects.toThrow()
    expect(await beginPayg(b, b)).toBe('https://checkout.stripe.com/test')
    await expect(beginPayg(b, b)).rejects.toThrow()
    expect(starts).toBe(2)
    async function send(secret = b.signingSecret, livemode = false) {
      const payload = JSON.stringify({
        id: 'evt_test',
        object: 'event',
        type: 'checkout.session.completed',
        livemode,
        data: { object: hint },
      })
      const signature = await Stripe.webhooks.generateTestHeaderStringAsync({
        secret,
        payload,
      })
      return (
        await receivePayg(
          b,
          new Request(b.origin + '/webhooks/stripe/payg', {
            method: 'POST',
            headers: { 'stripe-signature': signature },
            body: payload,
          })
        )
      ).status
    }
    expect(await send('wrong')).toBe(400)
    expect(await send(b.signingSecret, true)).toBe(400)
    session.payment_status = 'unpaid'
    expect(await send()).toBe(503)
    session.payment_status = 'paid'
    charge.amount_refunded = 1
    expect(await send()).toBe(503)
    charge.amount_refunded = 0
    charge.disputed = true
    expect(await send()).toBe(503)
    charge.disputed = false
    session.line_items.data[0].price.id = 'price_wrong'
    expect(await send()).toBe(503)
    session.line_items.data[0].price.id = b.price
    expect(edits).toBe(0)
    expect(await send()).toBe(503)
    expect(edits).toBe(1)
    expect(await send()).toBe(204)
    expect(await send()).toBe(204)
    expect(edits).toBe(2)
    expect([...keys]).toEqual(['topup-' + b.order])
    expect(
      await db
        .prepare('SELECT commit_id,commit_cents FROM credit_topups')
        .first()
    ).toEqual({ commit_id: 'commit', commit_cents: 1818 })
  } finally {
    vi.unstubAllGlobals()
    await mf.dispose()
  }
}, 60000)
