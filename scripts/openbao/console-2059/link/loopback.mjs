import { relay } from "./relay.mjs";
import http from "node:http";
const endpoint = "http://console-2059.invalid/release/53078342034/frame";
const parts = [];
for await(const b of process.stdin) parts.push(b);
const service = {
  async fetch(url,opts) {
    const data = Buffer.from(await opts.body.arrayBuffer());
    return new Promise((resolve,reject)=>{
      const r=http.request(url,{method:"POST", hostname:"127.0.0.1",port:Number(process.argv[2]),
        headers:{...opts.headers,Host:new URL(url).hostname,"Content-Length":data.length},
        signal:opts.signal},res=>resolve(new Response(res,{status:res.statusCode,headers:res.headers})));
      r.on("error",reject);
      r.end(data);
    });
  },
};
const reply=await relay(new Request(endpoint,{method:"POST",body:Buffer.concat(parts),
  headers:{"Content-Type":"application/octet-stream"}}),service,Date.now()+15000);
if(reply.status!==200) throw Error("relay refused");
process.stdout.write(Buffer.from(await reply.arrayBuffer()));
