import assert from "node:assert/strict";
import {model, provider, ratedUsage} from "../clawrouter/bedrock-au.mjs";

export function nativePart(event, tenant, policy) {
  assert.equal(event.tenant_id, tenant);
  assert.equal(event.policy_id, policy);
  assert.equal(event.credential_id, policy + "_key");
  assert.equal(event.grant_key, "oauth/tenants/" + tenant + "/" + provider);
  assert.equal(event.provider, provider);
  assert.equal(event.model, model);
  assert.match(event.request_id, /^(scout|inference)-[a-f0-9-]{36}$/);
  assert.equal(event.cached_input_tokens ?? 0, 0);
  assert.equal(event.cache_write_input_tokens ?? 0, 0);
  const {inputTokens,outputTokens,costMicros} =
    ratedUsage(event.input_tokens,event.output_tokens,event.actual_cost_micros);
  return {id:event.request_id,part:"native",inputTokens,outputTokens,costMicros};
}

function uncached(usage) {
  assert.equal(usage.cache_creation_input_tokens ?? 0, 0);
  assert.equal(usage.cache_read_input_tokens ?? 0, 0);
}
export function wirePart(id, wire, stream) {
  let inputTokens, outputTokens;
  if (stream) {
    let phase = 0;
    for (const line of wire.split(/\r?\n/)) {
      if (!line.startsWith("data:")) continue;
      const event = JSON.parse(line.slice(5));
      assert.ok(phase !== 3 && event.type !== "error");
      if (event.type === "message_start") {
        assert.equal(phase, 0);
        uncached(event.message.usage);
        inputTokens = event.message.usage.input_tokens;
        phase = 1;
      } else if (event.type === "message_delta") {
        assert.equal(phase, 1);
        uncached(event.usage);
        if (event.usage.input_tokens != null) assert.equal(event.usage.input_tokens,inputTokens);
        outputTokens = event.usage.output_tokens;
        assert.ok(event.delta?.stop_reason);
        phase = 2;
      } else if (event.type === "message_stop") {
        assert.equal(phase, 2);
        phase = 3;
      }
    }
    assert.equal(phase, 3);
  } else {
    const reply = JSON.parse(wire);
    assert.equal(reply.type,"message");
    assert.ok(reply.stop_reason);
    uncached(reply.usage);
    inputTokens = reply.usage.input_tokens;
    outputTokens = reply.usage.output_tokens;
  }
  assert.ok(Number.isSafeInteger(inputTokens) && inputTokens > 0);
  assert.ok(Number.isSafeInteger(outputTokens) && outputTokens >= 0);
  return {id,part:"wire",inputTokens,outputTokens};
}
