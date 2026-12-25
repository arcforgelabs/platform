import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { model, provider } from '../clawrouter/bedrock-au.mjs'
import { nativePart, wirePart } from './native-receipt.mjs'

const id = 'scout-' + randomUUID()
const tenant = 'c7k2mq', policy = 'box_bbc123'
test('only verified per-grant fields cross the writer boundary', () => {
  const event = {
    tenant_id: tenant, policy_id: policy, credential_id: policy + '_key',
    request_id: id, grant_key: 'oauth/tenants/' + tenant + '/' + provider,
    provider, model, input_tokens: 8, output_tokens: 1, actual_cost_micros: 2,
    content: 'ignored', authorization: 'ignored'
  }
  assert.deepEqual(nativePart(event,tenant,policy),
    {id,part:'native',model,inputTokens:8,outputTokens:1,costMicros:2})
  for (const key of ['tenant_id','policy_id','credential_id','request_id','grant_key','provider','model','actual_cost_micros','cached_input_tokens']) {
    assert.throws(() => nativePart({...event,[key]:'spoof'},tenant,policy))
  }
})

test('a truncated stream cannot supply settlement evidence', () => {
  const lines = [
    {type:'message_start',message:{usage:{input_tokens:8}}},
    {type:'message_delta',delta:{stop_reason:'end_turn'},usage:{output_tokens:1}},
    {type:'message_stop'}
  ].map(x => 'data: ' + JSON.stringify(x) + '\n\n')
  const complete = lines.join('')
  assert.deepEqual(wirePart(id,complete,true),{id,part:'wire',inputTokens:8,outputTokens:1})
  for (const wire of [lines[0],lines[0]+lines[1],lines[0]+lines[2],complete+lines[2],complete.slice(0,-3),complete+'data: {"type":"error"}']) {
    assert.throws(() => wirePart(id,wire,true))
  }
})
