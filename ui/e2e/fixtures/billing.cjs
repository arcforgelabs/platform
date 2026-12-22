// Local read-only billing adapter. Create the fixture once, then read every
// snapshot from the supplied SQLite file so edits survive server restarts.
const { DatabaseSync } = require('node:sqlite')
const fs = require('node:fs')
const path = require('node:path')
module.exports = function billing(file) {
  const db = new DatabaseSync(file)
  if (
    !db
      .prepare(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wallet'"
      )
      .get()
  ) {
    db.exec(fs.readFileSync(path.join(__dirname, 'billing-seed.sql'), 'utf8'))
  }
  db.exec('PRAGMA query_only=ON')
  return function readBilling(accountId, resource) {
    const now = Date.now()
    const row = db
      .prepare('SELECT * FROM wallet WHERE accountId=?')
      .get(accountId)
    if (!row) return null
    const { currency, revision } = row
    const snap = { accountId, currency, revision, asOf: now }
    if (resource === 'funding') {
      const {
        prepaidE8,
        heldE8,
        settledNotPostedE8,
        minimumCents,
        maximumCents,
        feeBps,
      } = row
      const presetsCents = db
        .prepare('SELECT cents FROM preset WHERE accountId=? ORDER BY cents')
        .all(accountId)
        .map((r) => r.cents)
      return {
        ...snap,
        expiresAt: now + 30000,
        state: 'verified',
        prepaidE8,
        heldE8,
        settledNotPostedE8,
        availableE8: prepaidE8 - heldE8 - settledNotPostedE8,
        purchaseOptions: { minimumCents, maximumCents, feeBps, presetsCents },
      }
    }
    if (resource === 'compute-estimate') {
      const rate = db
        .prepare('SELECT * FROM rate WHERE accountId=?')
        .get(accountId)
      return rate
        ? {
            ...snap,
            ...rate,
            state: 'quoted',
            unit: 'hour',
            expiresAt: now + 300000,
          }
        : null
    }
    if (resource === 'usage') {
      const rows = db
        .prepare('SELECT * FROM usageDay WHERE accountId=? ORDER BY date')
        .all(accountId)
      return {
        version: 1,
        accountId,
        currency,
        timeZone: 'UTC',
        through: now,
        nextCursor: null,
        days: rows.map(
          ({ date, computersMinor, tokensMinor, backupsMinor, pending }) => ({
            date,
            computersMinor,
            tokensMinor,
            backupsMinor,
            pending: !!pending,
          })
        ),
      }
    }
    return null
  }
}
