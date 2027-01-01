import { test } from "node:test";
import assert from "node:assert/strict";
import { relay } from "./relay.mjs";
const endpoint = "http://console-2059.invalid/release/53078342034/frame";
const headers = { "Content-Type":"application/octet-stream", "Authorization":"fixture" };
const request = (url=endpoint,body="fixture") => new Request(url,{method:"POST",headers,body});
const deadline = Date.now()+30000;
test("fixed destination without forwarded credentials",async()=>{
  const output=await relay(request(),{fetch:async(url,opts)=>{
    assert.equal(url,endpoint);
    assert.equal(opts.redirect,"manual");
    assert.equal(new Headers(opts.headers).has("authorization"),false);
    return new Response(opts.body);
  }},deadline);
  assert.equal(await output.text(),"fixture");
});
test("wrong route, expired job and oversized request never forwarded",async()=>{
  let sent = 0;
  const service={fetch(){sent++}};
  for (const [r,t] of [[request(endpoint+"?x"),deadline],[request(),1],
    [request(endpoint,new Uint8Array(4259841)),deadline]]) {
    assert.equal((await relay(r,service,t)).status,403);
  }
  assert.equal(sent,0);
});
test("refuse redirect and lost response",async()=>{
  for(const fetch of [async()=>Response.redirect("https://example.invalid/"),async()=>{throw Error()}]){
    assert.equal((await relay(request(),{fetch},deadline)).status,403);
  }
});
