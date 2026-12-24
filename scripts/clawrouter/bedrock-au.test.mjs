import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { endpoint, provider, profile, model, pricing, ratedUsage } from "./bedrock-au.mjs";

test("compiled provider pins Messages to one Australian model and its token rates", {skip: !process.env.AU_SNAPSHOT}, () => {
  const snapshot = JSON.parse(readFileSync(process.env.AU_SNAPSHOT));
  const match = snapshot.providers.filter(x=>x.id===provider);
  assert.equal(match.length,1);
  const [p]=match;
  assert.equal(p.endpoints.length,1);
  const [api]=p.endpoints;
  assert.equal(p.base_urls.default+api.path,endpoint);
  assert.equal(api.request_format,"anthropic.messages");
  assert.equal(api.response_format,"anthropic.messages");
  assert.equal(api.streaming,"sse");
  assert.equal(api.method,"POST");
  assert.ok(!api.modelPassthrough);
  assert.equal(p.auth.schemes[0].type,"bearer");
  assert.deepEqual(p.config_keys,[]);
  assert.deepEqual(p.models.map(x=>[x.id,x.upstream]),[[model,profile]]);
  for(const key of ["inputMicrosPerMillion","outputMicrosPerMillion","maxInputTokens","defaultMaxOutputTokens"])
    assert.equal(p.models[0].pricing[key],pricing[key]);
});
test("meter rejects unpriced tokens, overflow and mismatched cost",()=>{
  assert.equal(ratedUsage(8,1,2).usdNanos,1430);
  assert.throws(()=>ratedUsage(8,1,1));
  assert.throws(()=>ratedUsage(65537,1,7210));
  assert.throws(()=>ratedUsage(1,1537,846));
});
