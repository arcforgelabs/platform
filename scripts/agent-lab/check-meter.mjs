// Isolated local check. No billing socket, credential, or provider transport.
import { DatabaseSync } from 'node:sqlite'
import { bedrockMeter } from '../billing/bedrock-meter.mjs'
import assert from 'node:assert/strict'

export function fixture(account) {
  const db = new DatabaseSync(':memory:')
  const events = []
  const meter = bedrockMeter({
    account, db, product:'shared', metric:'test', capMicros:225000,
    payer: () => ({customer:account, contract:'test-contract'}),
    balance: async () => ({balanceE8:100000000,commits:[]}),
    validate: async () => {},
    toAudE8: n => Math.ceil(n*0.15),
    async metronome(method,path,body) {
      if (method === 'GET') return {status:200,data:{data:[]}}
      assert.equal(path,'/v1/ingest')
      events.push(...body)
      return {status:200}
    }
  })
  return {meter,events,db}
}
