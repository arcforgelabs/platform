import { createServer } from 'vite'
import assert from 'node:assert/strict'
import { createHmac } from 'node:crypto'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

test('private checkout isolates aliases, resumes after restart and settles a verified session once', async (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'private-billing-'))
  let service
  t.after(() => {
    service?.close()
    rmSync(dir, { recursive: true, force: true })
  })
  const server = await createServer({
    configFile: false,
    envDir: false,
    logLevel: 'silent',
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true },
    plugins: [
      {
        name: 'migration',
        load(id) {
          if (
            id.endsWith('0004_credit_topups.sql') ||
            id.endsWith('0006_credit_usage.sql')
          )
            return 'export default ' + JSON.stringify(readFileSync(id, 'utf8'))
        },
      },
    ],
  })
  t.after(() => server.close())
  const { openBilling } = await server.ssrLoadModule('/e2e/private-billing.mjs')
  const config = {
    toAudE8(nanos) { return Math.round(nanos * 0.15) },
    stripeAccount: 'acct_test',
    stripeKey: 'sk_test_fake',
    metronomeSandboxKey: 'fake',
    dbPath: join(dir, 'billing.sqlite'),
    priceId: 'price_test',
    origin: 'http://127.0.0.1:32886',
  }
  const card = 'cdf72c4a-ffd1-436c-8450-280717703301'
  const price = {
    id: config.priceId,
    product: 'prod_fixture',
    active: true,
    currency: 'aud',
    type: 'one_time',
    unit_amount: 5000,
    tax_behavior: 'exclusive',
    livemode: false,
  }
  const customer = 'dd633dcc-fb10-476f-ac18-a7d4f93b4de6',
    contract = '5defe07b-3266-45e6-8f56-c7a2764bf3aa'
  const shared = 'eb4743f0-04e1-4d47-ad7b-97faa1aa9281'
  let created = false
  let ingested = 0, lostDay
  let session,
    edits = 0,
    collide = true,
    untrusted = true
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    const path = new URL(url).pathname
    const json = (x) => Response.json(x)
    if (path === '/v1/customers/' + customer + '/invoices') {
      const product_id = 'e4ffd4d3-956f-4ec7-97ef-bbfefd520d8d'
      return json({ data: ingested ? [{
        id:'draft', customer_id:customer, contract_id:contract, status:'DRAFT',
        line_items:[
          {product_id,type:'usage',total:10.91},
          {product_id,type:'applied_commit_or_credit',total:-10.91,commit_id:'commit'}
        ],
      }] : [] })
    }
    switch (path) {
      case '/v1/account':
        return json({ id: config.stripeAccount })
      case '/v1/contract-pricing/rate-cards/get':
        return json({ data: { id: card } })
      case '/v1/customers':
        return json({
          data:
            init.method === 'POST'
              ? { id: customer }
              : collide
                ? [{ id: 'existing' }]
                : created
                  ? [
                      {
                        id: customer,
                        ingest_aliases: [session.metadata.account_id],
                      },
                    ]
                  : [],
          next_page: null,
        })
      case '/v1/prices/price_test':
        return json(price)
      case '/v1/checkout/sessions': {
        const form = new URLSearchParams(init.body)
        const topup_id = form.get('metadata[topup_id]'),
          account_id = form.get('metadata[account_id]')
        assert.notEqual(account_id, 'c7k2mq')
        assert.equal(
          form.get('success_url'),
          config.origin + '/?topup=' + topup_id
        )
        // The checkout charges the credit and service fee separately.
        assert.equal(form.get('line_items[0][price_data][unit_amount]'), '5000')
        assert.equal(form.get('line_items[1][price_data][unit_amount]'), '1250')
        const line = (amount, product) => ({
          price: { ...price, unit_amount: amount, product },
          currency: 'aud',
          quantity: 1,
          amount_subtotal: amount,
          amount_discount: 0,
          amount_tax: amount / 10,
          amount_total: amount + amount / 10,
        })
        session = {
          id: 'cs_test_session',
          object: 'checkout.session',
          livemode: false,
          metadata: { topup_id, account_id },
          client_reference_id: topup_id,
          mode: 'payment',
          status: 'complete',
          payment_status: 'paid',
          currency: 'aud',
          amount_subtotal: 6250,
          amount_total: 6875,
          automatic_tax: { enabled: true, status: 'complete' },
          total_details: {
            amount_discount: 0,
            amount_tax: 625,
            amount_shipping: 0,
          },
          line_items: {
            has_more: false,
            data: [
              line(5000, { id: price.product }),
              line(1250, { id: 'prod_fee', metadata: { credit_fee: topup_id } }),
            ],
          },
          invoice: {
            created: 1700000000,
            number: 'INV-TEST',
            livemode: false,
            currency: 'aud',
            amount_paid: 6875,
            status: 'paid',
          },
        }
        return json({ ...session, url: 'https://checkout.stripe.com/test' })
      }
      case '/v1/contract-pricing/rate-cards/getRates':
        return json({
          data: [
            {
              product_id: 'e4ffd4d3-956f-4ec7-97ef-bbfefd520d8d',
              entitled: true,
              rate: {
                rate_type: 'FLAT',
                price: 10.91,
                credit_type: { id: '876f700e-bb2a-48d4-85e6-aa30f23fa150' },
              },
            },
          ],
        })
      case '/v1/ingest': {
        const [event] = JSON.parse(init.body)
        assert.equal(
          event.customer_id,
          event.event_type === 'shared_aud_usage'
            ? customer
            : session.metadata.account_id
        )
        if (event.event_type === 'shared_aud_usage') {
          assert.deepEqual(event.properties, {
            service: 'ai',
            amount_aud_1e8: '36548',
          })
          ingested++
          return json({})
        }
        assert.equal(event.event_type, 'claw_day')
        if (!lostDay) {
          lostDay = event
          throw Error('lost acknowledgement')
        }
        assert.deepEqual(event, lostDay)
        ingested++
        return json({})
      }
      case '/v1/events': {
        const event = {
          id: 'evt_test',
          type: 'checkout.session.completed',
          livemode: false,
          data: { object: session },
        }
        return json({
          object: 'list',
          has_more: false,
          data: untrusted
            ? [
                { ...event, livemode: true },
                {
                  ...event,
                  data: { object: { ...session, id: 'cs_test_another' } },
                },
              ]
            : [event, event],
        })
      }
      case '/v1/checkout/sessions/cs_test_session':
        return json(session)
      case '/v2/contracts/list':
        return json({
          data: created
            ? [
                {
                  id: contract,
                  customer_id: customer,
                  rate_card_id: card,
                  starting_at: '2025-01-01T00:00:00Z',
                  usage_filter: [],
                  scheduled_charges: [],
                  commits: [
                    {
                      type: 'PREPAID',
                      invoice_schedule: {
                        do_not_invoice: false,
                        schedule_items: [],
                      },
                    },
                  ],
                  transitions: [],
                  usage_statement_schedule: {
                    frequency: 'MONTHLY',
                    billing_anchor_date: '2025-01-01T00:00:00+00:00',
                  },
                },
              ]
            : [],
        })
      case '/v1/contracts/create':
        assert.equal(JSON.parse(init.body).overrides[0].product_id, shared)
        created = true
        return json({ data: { id: contract } })
      case '/v1/contracts/getContractRateSchedule':
        return json({
          data: [
            {
              starting_at: '2025-01-01T00:00:00Z',
              rate_card_id: card,
              product_id: shared,
              entitled: true,
              list_rate: {
                rate_type: 'FLAT',
                price: 1,
                credit_type: {
                  id: '876f700e-bb2a-48d4-85e6-aa30f23fa150',
                  name: 'AUD',
                },
              },
            },
          ],
        })
      case '/v2/contracts/edit':
        edits++
        assert.equal(
          JSON.parse(init.body).add_commits[0].access_schedule.schedule_items[0]
            .amount,
          50
        )
        return json({ data: { edit: { add_commits: [{ id: 'commit' }] } } })
      case '/v1/contract-pricing/products/get':
        return json({
          data: {
            current: {
              billable_metric_id: '78f6a7d5-1f23-4650-a768-9d2ed8c506e4',
              quantity_conversion: {
                conversion_factor: 100000000,
                operation: 'divide',
              },
            },
          },
        })
      case '/v2/contracts/get':
        if (!JSON.parse(init.body).include_balance)
          return json({
            data: {
              id: contract,
              customer_id: customer,
              rate_card_id: card,
              overrides: [
                {
                  product: { id: 'eb4743f0-04e1-4d47-ad7b-97faa1aa9281' },
                  entitled: true,
                },
              ],
            },
          })
        assert.equal(JSON.parse(init.body).include_balance, true)
        return json({
          data: {
            id: contract,
            customer_id: customer,
            rate_card_id: card,
            commits: [
              {
                type: 'PREPAID',
                id: 'commit',
                product: { id: 'b846d824-874b-4071-93c5-d276fc168314' },
                balance: ingested ? 39.09 : 50,
              },
            ],
          },
        })
      default:
        throw Error(path)
    }
  })
  await assert.rejects(openBilling(config))
  collide = false
  service = await openBilling(config)

  const [{ sku }] = await service.packs()
  assert.throws(() =>
    service.create({ accountId: 'c00000', uid: 'owner', sku })
  )
  await service.create({ accountId: 'c7k2mq', uid: 'owner', sku })
  const payload = JSON.stringify({
    id: 'evt_test',
    type: 'checkout.session.completed',
    livemode: false,
    data: { object: session },
  })
  const secret = 'whsec_synthetic'
  const time = Math.floor(Date.now() / 1000)
  const signature = createHmac('sha256', secret)
    .update(time + '.' + payload)
    .digest('hex')
  const hook = () =>
    new Request(config.origin + '/webhooks/stripe', {
      method: 'POST',
      body: payload,
      headers: { 'stripe-signature': 't=' + time + ',v1=' + signature },
    })
  assert.equal(await service.webhook(hook(), 'whsec_incorrect'), 400)
  await service.poll()
  assert.equal(edits, 0)
  service.close()
  service = await openBilling(config)
  untrusted = false
  await Promise.all([service.poll(), service.poll()])
  await service.poll()
  assert.equal(await service.webhook(hook(), secret), 200)
  assert.equal(service.signed(), 1)
  assert.equal(edits, 1)
  await assert.rejects(service.usage())
  service.close()
  service = await openBilling(config)
  const clock = Date.now
  try {
    Date.now = () => clock() + 86400000
    await service.recover()
  } finally {
    Date.now = clock
  }
  assert.equal((await service.usage()).result, 'already')
  assert.equal(ingested, 1)
  const turn = {
    id: 'scout-11111111-1111-4111-8111-111111111111',
    tokens: 2043,
    model: 'bedrock-au/au.anthropic.claude-haiku-5-5',
    inputTokens: 2000, outputTokens: 43, costMicros: 244, usdNanos: 243650,
  }
  await assert.rejects(service.inference(turn))
  assert.equal((await service.reserve(turn)).funded, true)
  await service.inference(turn)
  await service.inference(turn)
  await assert.rejects(service.inference({ ...turn, tokens: 1 }))
  await assert.rejects(service.inference({ ...turn, costMicros: 10000 }))
  assert.equal(ingested, 2)
  assert.equal(service.receipts()[0].state, 'accepted')
  const first = service.receipts()[0]
  const day = first.at.slice(0,10)
  assert.equal(service.receiptPage(false, day, day, '~')[0].id, first.id)
  assert.deepEqual(service.receiptPage(false, day, day, first.id), [])
  assert.deepEqual(service.receiptPage(true, day, day, '~'), [])
  const followUp = { ...turn, id: 'scout-22222222-2222-4222-8222-222222222222' }
  await assert.rejects(service.queue(followUp))
  assert.equal((await service.reserve(followUp)).funded, true)
  service.release(followUp)
  await assert.rejects(service.reserve(followUp))
  followUp.id = 'scout-33333333-3333-4333-8333-333333333333'
  assert.equal((await service.reserve(followUp)).funded, true)
  await service.queue(followUp)
  await service.flush()
  await service.inference(followUp)
  assert.equal(ingested, 3)
  assert.deepEqual(await service.balance(), { cents: 3909, balanceE8: 3909000000 })
  assert.deepEqual(await service.statement(), {
    cents: 3909, balanceE8: 3909000000,
    invoices: [
      { reference: 'INV-TEST', issuedAt: 1700000000000, amountPaidMinor: 6875 },
    ],
  })
  assert.deepEqual(await service.status(), {
    events: 1,
    granted: 1,
    grantedCents: 5000,
    invoicePaid: true,
  })
})
