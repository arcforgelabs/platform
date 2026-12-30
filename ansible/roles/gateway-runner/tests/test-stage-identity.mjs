import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';

const dir=mkdtempSync(join(tmpdir(),'identity-'));
const path=join(dir,'fixture.sock');
const input='https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/get-identity';
let calls=0;
const server=createServer(socket=>socket.once('data',data=>{
  calls++;
  assert.equal(data.toString(),'fixture.only.example\n');
  socket.end('{"fixture":true}');
}));
try {
  server.listen(path);
  await once(server,'listening');
  const source=readFileSync(new URL('../files/stage-identity.mjs',import.meta.url),'utf8');
  globalThis.fetch=async()=>{ throw new Error('no network'); };
  await import('data:text/javascript;base64,'+Buffer.from(source.replace('/run/stage-2835-identity.sock',path)).toString('base64'));
  const opts={headers:{Cookie:'CF_Authorization=fixture.only.example'},redirect:'manual'};
  await assert.rejects(fetch(input+'?other',opts),/no network/);
  await assert.rejects(fetch(input.replace('arcforgelabs','other'),opts),/no network/);
  for(const diff of [{method:'POST'},{redirect:'follow'},{headers:{}},{headers:{...opts.headers,other:'value'}}]){
    await assert.rejects(fetch(input,{...opts,...diff}),/Invalid identity request/);
  }
  assert.equal(calls,0);
  assert.deepEqual(await (await fetch(input,opts)).json(),{fixture:true});
  assert.equal(calls,1);
} finally {
  server.close();
  rmSync(dir,{recursive:true,force:true});
}
