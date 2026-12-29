// Local statement preview only. Never write to the payer or the usage ledger.
// Model the same gateway fleet for each of the last 30 UTC days, including
// a partial current day. One gateway can serve several agents.
export function infrastructureReceipts(scope, agents, now = Date.now()) {
  const { account, customer, contract, start, end } = scope
  const hosts = new Set(
    agents.filter((a) => a.account === account).map((a) => a.host)
  )
  const receipts = []
  for (let age = 0; age < 30; age++) {
    const date = new Date(now - age * 86400000).toISOString().slice(0, 10)
    if (date < start || date > end) continue
    const hours = age ? 24 : new Date(now).getUTCHours() + 1
    for (const host of hosts) {
      // Sample rates per gateway, in AUD hundred-millionths.
      for (const [service, meter, quantity, amount] of [
        ['compute', 'vultr_hour', hours, hours * 2000000],
        ['storage', 'r2_gb_month', hours / 72, hours * 50000],
      ]) {
        receipts.push({
          contract,
          meter,
          quantity,
          pending: false,
          event: {
            transaction_id: ['preview', account, host, date, meter].join('-'),
            customer_id: customer,
            timestamp: date + 'T00:00:00Z',
            event_type: 'shared_aud_usage',
            properties: { service, amount_aud_1e8: String(amount) },
          },
        })
      }
    }
  }
  return receipts
}
