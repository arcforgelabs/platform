import { readFile } from 'node:fs/promises'

export async function observation(host) {
  if (!['bbc123','bef456','bst234'].includes(host)) throw Error('Unknown VM')
  const row = JSON.parse(await readFile('/run/arc-console-observations/'+host,'utf8'))
  if (!(Math.abs(Date.now()-row.at)<125000)) throw Error('No current observation')
  return row
}

export async function systems(accountId, agents) {
  const computers = await Promise.all(agents.filter(a=>a.host===a.id).map(async ({id})=>{
    const row = await observation(id).catch(()=>null)
    return {
      computerId:id,label:id,backupClawId:null,history:null,desktop:null,
      capabilities:{resourceHistory:!!row,desktop:false},
      spec: row && {
        os:row.os,cpu:row.cpu,ram:row.ram,volumes:row.volumes,
        cpuHistory:row.history.map(r=>r[1]),memoryHistory:row.history.map(r=>r[2]),
        timestamps:row.history.map(r=>r[0]),
      },
    }
  }))
  return Response.json({accountId,computers})
}

export async function observations(agents,from,until) {
  const results = await Promise.allSettled(agents.map(async a=>{
    const {sessions}=await observation(a.host)
    return sessions.filter(([id,,at])=>id===(a.id===a.host?'main':a.id)&&at>=from&&at<until)
      .map(([,id,at])=>({agent:a.id,at_ms:at,id:a.id+'-'+id,status:'unknown'}))
  }))
  const partial=results.some(r=>r.status==='rejected')
  return {partial,rows:results.flatMap(r=>r.status==='fulfilled'?r.value:[])}
}
