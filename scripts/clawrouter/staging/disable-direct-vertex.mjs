// Staging uses the OpenRouter route only. Never load a direct Google signing key.
import {createHash} from 'node:crypto'
import {readFileSync,writeFileSync} from 'node:fs'
const path='worker/provider-vertex.ts'
const src=readFileSync(path,'utf8')
if(createHash('sha256').update(src).digest('hex')!=='809a8dba73e5d17cf519e2983d630284e61943c90d5a3e79973af54ebdbe8c6a'){
  throw new Error('Review the new upstream Vertex credential path before building staging')
}
const start=src.indexOf('export async function importVertexServiceAccountKey(')
const end=src.indexOf('export function vertexTokenRequest(')
if(start<0||end<=start)throw new Error('Missing Vertex credential boundary')
const disabled=`export async function importVertexServiceAccountKey(_pem: string): Promise<CryptoKey> {
  throw new Error("staging_direct_vertex_disabled");
}
export async function createVertexAssertion(..._args: unknown[]): Promise<string> {
  throw new Error("staging_direct_vertex_disabled");
}

`
writeFileSync(path,src.slice(0,start)+disabled+src.slice(end))
