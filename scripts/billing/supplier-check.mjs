// Compare our settled calls with a supplier's own request records.
// Pure and read-only. Each provider supplies a reader that returns
// { supplierId, model, success, inputTokens, outputTokens, usdNanos }.
export function compareSupplier(calls, records) {
  const report = {
    matched: 0, // same request, same tokens, same cost
    different: [], // same request, different tokens
    priced: [], // same tokens, but the supplier's cost is not ours
    unsettled: [], // we have a supplier ID and still hold money, whatever the supplier shows
    unknown: [], // the supplier has a request that we do not
    missing: [], // we charged for a request that the supplier does not show
    unlinked: [], // we charged or still hold money without a supplier ID
    ourUsdNanos: 0,
    supplierUsdNanos: 0,
  }
  const byId = new Map()
  for (const call of calls) {
    if (call.supplierId) {
      const key = JSON.stringify([call.model, call.supplierId])
      if (byId.has(key)) throw Error('Duplicate supplier ID in our calls')
      byId.set(key, call)
    } else report.unlinked.push(call.id)
    report.ourUsdNanos += call.rating?.usdNanos ?? 0
  }
  const seen = new Set()
  for (const record of records) {
    if (seen.has(record.supplierId)) throw Error('Duplicate supplier record')
    seen.add(record.supplierId)
    report.supplierUsdNanos += record.usdNanos
    const used = record.inputTokens || record.outputTokens || record.usdNanos
    const key = JSON.stringify([record.model, record.supplierId])
    const call = byId.get(key)
    byId.delete(key)
    if (!call) {
      if (record.success || used) report.unknown.push(record.supplierId)
    } else if (!call.rating) {
      report.unsettled.push(call.id)
    } else if (
      call.rating.inputTokens === record.inputTokens &&
      call.rating.outputTokens === record.outputTokens
    ) {
      // A supplier log can round its cost. Allow one microdollar for each request.
      if (Math.abs(call.rating.usdNanos - record.usdNanos) > 1000)
        report.priced.push(call.id)
      else report.matched++
    } else report.different.push(call.id)
  }
  for (const call of byId.values()) report[call.rating ? 'missing' : 'unsettled'].push(call.id)
  report.agrees = ['different', 'priced', 'unsettled', 'unknown', 'missing', 'unlinked'].every(
    (k) => report[k].length === 0
  )
  return report
}
