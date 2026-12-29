import {readFileSync,writeFileSync} from 'node:fs'
import {stagingGate} from './gate.mjs'
const src=readFileSync(process.argv[2],'utf8')
const page=readFileSync(new URL('dashboard.html',import.meta.url),'utf8')
// A later reviewed source change supplies the two public pins after Access readback.
const workspace=JSON.parse(readFileSync(new URL('workspace.json',import.meta.url),'utf8'))
if(workspace !== null && (!/^[a-f0-9]{64}$/.test(workspace.aud) ||
  !/^[a-f0-9]{64}$/.test(workspace.subjectHash) ||
  Object.keys(workspace).sort().join(',') !== 'aud,subjectHash')) throw Error('Invalid staging Access pins')
const anchor='index_default as default'
if(src.split(anchor).length!==2 || !src.includes('GrantCredentialObject,'))throw Error('Unexpected router exports')
writeFileSync(process.argv[3],src.replace(anchor,'staffStage as default')+'\nconst staffStage = ('+stagingGate.toString()+')(index_default,'+JSON.stringify(page)+','+JSON.stringify(workspace)+');\n')
