// Preserve OpenClaw's identity and profile checks. Only transport its existing
// team identity GET across the network namespace. All other fetches stay local.
import {createConnection} from 'node:net';
const endpoint = 'https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/get-identity';
const original = globalThis.fetch;
globalThis.fetch = async function(input, init) {
  if (input !== endpoint) return original(input, init);
  const headers = new Headers(init?.headers);
  const assertion = /^CF_Authorization=([\w-]+\.[\w-]+\.[\w-]+)$/.exec(headers.get('cookie') ?? '');
  if (!assertion || (init.method ?? 'GET') !== 'GET' || init.body != null ||
      init.redirect !== 'manual' || [...headers].length !== 1 || assertion[1].length >= 32768)
    throw new Error('Invalid identity request');
  return new Promise((resolve, reject) => {
    const socket = createConnection({path:'/run/stage-2835-identity.sock',signal:init.signal});
    const chunks = [];
    let size = 0;
    const fail = () => { socket.destroy(); reject(new Error('Identity unavailable')); };
    socket.setTimeout(8000, fail);
    socket.on('error',fail);
    socket.on('connect',()=>socket.write(assertion[1]+'\n'));
    socket.on('data',chunk=>{
      size += chunk.length;
      if (size > 131072) return fail();
      chunks.push(chunk);
    });
    socket.on('end',()=>{
      if (!size) return fail();
      resolve(new Response(Buffer.concat(chunks),{headers:{'content-type':'application/json'}}));
    });
    socket.on('close',fail);
  });
};
