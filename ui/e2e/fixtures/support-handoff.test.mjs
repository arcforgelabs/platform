import {test} from 'node:test'
import assert from 'node:assert/strict'
import {handoff} from './support-handoff.mjs'

function lab(t) {
  const state={owner:2,revision:1,generated:0,posts:[],duringRun:()=>{}}
  t.mock.method(globalThis,'fetch',async(url,{headers,method,body})=>{
    assert.ok(url.startsWith('http://127.0.0.1:32900/api/v1/'))
    if(method==='POST') {
      assert.ok(url.endsWith('/messages'))
      const message=JSON.parse(body)
      assert.equal(message.private,true)
      state.posts.push(message)
      return Response.json({private:true,conversation_id:41})
    }
    if(url.endsWith('/profile'))return Response.json({id:headers.authorization==='Bearer local'?1:3})
    if(url.endsWith('/inbox_members/1'))return Response.json({payload:[{id:2},{id:3}]})
    if(url.endsWith('/messages'))return Response.json({payload:[{
      id:22,conversation_id:41,inbox_id:1,private:true,message_type:1,content:'@Support Lab help',
      sender:{id:2,type:'user',name:'Avery'}
    }]})
    return Response.json({id:41,account_id:1,inbox_id:1,status:'open',meta:{
      channel:'Channel::Api',assignee_type:'User',assignee:state.owner?{id:state.owner}:null,hmac_verified:true
    }})
  })
  const api=handoff({accountId:1,inboxId:1,token:'local',
    reader:{publishedGuide:async()=>({text:'[]'})},
    context:async()=>({history:[{id:state.revision}]}),
    generate:async input=>{state.generated++;state.duringRun(input);return 'Private answer'}
  })
  return {state,api}
}

test('reassignment and newer public messages invalidate in-flight drafts',async t=>{
  const {state,api}=lab(t)
  state.duringRun=()=>{state.owner=3}
  await api.mention(41,22)
  await api.mention(41,22)
  assert.equal(state.generated,1)
  state.owner=2
  state.duringRun=()=>{state.revision++}
  await api.mention(41,22)
  assert.equal(state.generated,2)
  assert.equal(state.posts.length,0)
})
test('personal assistance requires human assignment and stays off the desk',async t=>{
  const {state,api}=lab(t)
  state.duringRun=input=>assert.equal(input.copilot,3)
  assert.equal(await api.ask(41,'question','Bearer other'),'Private answer')
  state.owner=null
  assert.equal(await api.ask(41,'question','Bearer other'),undefined)
  assert.equal(state.generated,1)
  assert.equal(state.posts.length,0)
})
