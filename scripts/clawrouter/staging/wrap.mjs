import {readFileSync,writeFileSync} from 'node:fs'
import {stagingGate} from './gate.mjs'
const src=readFileSync(process.argv[2],'utf8')
const page=readFileSync(new URL('dashboard.html',import.meta.url),'utf8')
const anchor='index_default as default'
if(src.split(anchor).length!==2 || !src.includes('GrantCredentialObject,'))throw Error('Unexpected router exports')
writeFileSync(process.argv[3],src.replace(anchor,'staffStage as default')+'\nconst staffStage = ('+stagingGate.toString()+')(index_default,'+JSON.stringify(page)+');\n')
