// Offline only. Local disk and SQL are real. No Metronome or provider traffic.
import { DatabaseSync } from 'node:sqlite'
import { randomUUID } from 'node:crypto'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { strict as assert } from 'node:assert'
import { bedrockMeter } from '../billing/bedrock-meter.mjs'

const dir = mkdtempSync(join(tmpdir(),'native-bench-'))
const db = new DatabaseSync(join(dir,'meter.db'))
try {
  db.exec(`PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
    CREATE TABLE credit_usage(account_id,cents,kind,sent_at);
    CREATE TABLE credit_topups(account_id,commit_id,commit_cents,paid_at);`)
  db.prepare("INSERT INTO credit_topups VALUES('test','test',5000,?)").run(Date.now())
  let reads = 0
  const open = () => bedrockMeter({
    db, account:'test',sharedAlias:'test',product:'test',metric:'test',capMicros:225000,
    payer: () => ({customer:'test',contract:'test'}),
    validate: async () => {},
    balance: async () => {reads++; return {balanceE8:5000000000,commits:['test']}},
    metronome: async method => {
      assert.equal(method,'GET')
      return {status:200,data:{data:[]}}
    },
    toAudE8: value => Math.ceil(value*0.15)
  })
  const report = (name,samples) => {
    samples.sort((a,b)=>a-b)
    console.log(name,'ms p50/p95/p99',...[50,95,99].map(p=>samples[Math.ceil(samples.length*p/100)-1].toFixed(4)))
  }
  const hot = [], cold = [], settle = []
  for (let i=0;i<1050;i++) {
    const meter = open()
    for (const sample of [cold,hot]) {
      const id = 'scout-'+randomUUID()
      const start = performance.now()
      const hold = await meter.reserve({id,paired:true})
      const end = performance.now()
      assert.equal(hold.paired,true)
      const usage = {id,inputTokens:8,outputTokens:1}
      const before = performance.now()
      assert.equal(meter.record({...usage,part:'wire'}),false)
      assert.equal(meter.record({...usage,part:'native',costMicros:2}),true)
      const after = performance.now()
      if (i>=50) {
        sample.push(end-start)
        settle.push(after-before)
      }
    }
  }
  assert.equal(reads,1050)
  report('cached admission',hot)
  report('mock refresh admission',cold)
  report('two receipt writes',settle)
} finally {
  db.close()
  rmSync(dir,{recursive:true})
}
