// Only synthetic account data crosses this socket. All provider bindings
// and settlement work stay in the private sandbox service.
import { request } from 'node:http'

async function call(path, payload) {
  const body = payload && JSON.stringify(payload)
  const response = await new Promise((resolve, reject) => {
    const req = request(
      {
        socketPath: '/run/arc-billing/billing.sock',
        agent: false,
        path,
        method: body ? 'POST' : 'GET',
        signal: AbortSignal.timeout(30000),
        headers: body
          ? {
              'content-type': 'application/json',
              'content-length': Buffer.byteLength(body),
            }
          : {},
      },
      resolve
    )
    req.on('error', reject)
    req.end(body)
  })
  if (![200, 201].includes(response.statusCode)) {
    response.destroy()
    throw Error('Sandbox unavailable')
  }
  let text = ''
  response.setEncoding('utf8')
  for await (const chunk of response) {
    text += chunk
    if (text.length > 16384) throw Error('Invalid sandbox response')
  }
  return JSON.parse(text)
}

function checkedBalance(balanceE8) {
  if (!Number.isSafeInteger(balanceE8) || balanceE8 < 0)
    throw Error('Invalid sandbox balance')
  return balanceE8
}

export function sandboxCredits(send = call) {
  return {
    async hasStudio() { return (await send('/bindings')).studio === true },
    async sharedUsage({ account, customer, contract, start, end }) {
      if (!['c7k2mq','c235hc'].includes(account)) throw Error('Unknown payer')
      const path = account === 'c235hc' ? '/studio/receipts' : '/receipts'
      const paged = (await send('/bindings')).receiptPages === true
      const rows = paged ? [] : await send(path)
      let before = ''
      while (paged) {
        const page = await send(path+'?start='+start+'&end='+end+'&before='+before)
        rows.push(...page)
        if (page.length < 64) break
        const last = page.at(-1).id
        if (!last || (before && last >= before)) throw Error('Invalid receipt cursor')
        before = last
      }
      return rows
        .filter(
          (row) => row.at.slice(0, 10) >= start && row.at.slice(0, 10) <= end
        )
        .map((row) => ({
          contract,
          meter: 'tokens',
          quantity: row.tokens,
          pending: !row.sent,
          event: {
            transaction_id: row.id,
            customer_id: customer,
            timestamp: row.at,
            event_type: 'shared_aud_usage',
            properties: {
              service: 'ai',
              amount_aud_1e8: String(row.amount_e8),
            },
          },
        }))
    },
    async packs() {
      const { packs } = await send('/packs')
      return packs.map(({ sku, label, price_cents }) => ({
        sku,
        label,
        price_cents,
      }))
    },
    async create(input) {
      const { topup_id, url } = await send('/topups', input)
      if (
        typeof topup_id !== 'string' ||
        new URL(url).origin !== 'https://checkout.stripe.com'
      )
        throw Error('Invalid sandbox checkout')
      return { topup_id, url }
    },
    async funding(account) {
      if (!['c7k2mq','c235hc'].includes(account)) throw Error('Unknown payer')
      const { balanceE8,heldE8=0,settledNotPostedE8=0 } = await send(account==='c235hc'?'/studio/balance':'/balance')
      const availableE8 = Math.max(0,checkedBalance(balanceE8)-checkedBalance(heldE8)-checkedBalance(settledNotPostedE8))
      return { prepaidE8:balanceE8,heldE8,settledNotPostedE8,availableE8 }
    },
    async statement(accountId) {
      const { balanceE8, invoices } = accountId==='c235hc'
        ? {...await send('/studio/balance'),invoices:[]}
        : await send('/statement')
      const paid = invoices
        .map(({ reference, issuedAt, amountPaidMinor }) => {
          if (
            typeof reference !== 'string' ||
            !reference ||
            !Number.isSafeInteger(issuedAt) ||
            issuedAt <= 0 ||
            issuedAt > 8640000000000000 ||
            !Number.isSafeInteger(amountPaidMinor) ||
            amountPaidMinor < 0
          )
            throw Error('Invalid sandbox invoice')
          return {
            id: reference,
            reference,
            issuedAt,
            status: 'paid',
            currency: 'AUD',
            totalMinor: amountPaidMinor,
            paidMinor: amountPaidMinor,
            hosted: false,
          }
        })
        .sort((a, b) => b.issuedAt - a.issuedAt)
      return {
        accountId,
        state: 'observed',
        currency: 'AUD',
        sandbox: true,
        prepaidAudMinor: checkedBalance(balanceE8) / 1e6,
        periods: [],
        profile: null,
        latestInvoicesPaidMinor: paid[0]?.paidMinor ?? 0,
        latestInvoicesCreditAppliedMinor: 0,
        invoices: paid,
        nextCursor: null,
        historyIncomplete: false,
      }
    },
  }
}
