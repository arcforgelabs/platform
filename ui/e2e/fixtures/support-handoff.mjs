// Lab-only local transport. A private Chatwoot note is team-visible, so
// personal Copilot requests never traverse the conversation's messages API.
import {createServer} from 'node:http'
import {chmodSync,rmSync} from 'node:fs'

export async function startCopilot(ask) {
  const path='/run/arc-support-lab/hooks/copilot.sock'
  rmSync(path,{force:true})
  const server=createServer(async(req,res)=>{
    try {
      if(req.method!=='POST'||req.url!=='/ask'||!/^Bearer [a-zA-Z0-9_.-]+$/.test(req.headers.authorization??'')) throw Error()
      let body=''
      for await (const chunk of req.setEncoding('utf8')) {
        body+=chunk
        if(body.length>12000) throw Error()
      }
      const {conversation,question}=JSON.parse(body)
      if(!Number.isSafeInteger(conversation)||conversation<1||typeof question!=='string'||
         !question.trim()||question.length>4000) throw Error()
      const answer=await ask(conversation,question,req.headers.authorization)
      if(!answer) throw Error()
      res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'}).end(JSON.stringify({answer}))
    } catch { res.writeHead(403).end() }
  })
  await new Promise((ok,fail)=>server.once('error',fail).listen(path,ok))
  chmodSync(path,0o600)
}

export function handoff({accountId,inboxId,token,context,generate,reader}) {
  const admin='Bearer '+token
  async function read(path,authorization=admin,post) {
    const response=await fetch('http://127.0.0.1:32900/api/v1/'+path,{
      redirect:'error',headers:{authorization,'Content-Type':'application/json'},
      method:post?'POST':'GET',body:post?JSON.stringify(post):undefined,
      signal:AbortSignal.timeout(10000)
    })
    if(!response.ok) throw Error('Local desk refused')
    return response.json()
  }
  const route=c=>'accounts/'+accountId+'/conversations/'+c
  async function human(id) {
    if(!Number.isSafeInteger(id)||id<1||id===(await read('profile')).id) return false
    const {payload}=await read('accounts/'+accountId+'/inbox_members/'+inboxId)
    return payload.some(user=>user.id===id)
  }
  async function assignment(c,auth=admin) {
    const desk=await read(route(c),auth)
    if(desk.id!==c||desk.inbox_id!==inboxId||desk.account_id!==accountId||
       desk.status!=='open'||desk.meta?.channel!=='Channel::Api'||desk.meta.hmac_verified!==true||
       desk.meta.ai_assignee) throw Error('Unverified ticket')
    const owner=desk.meta.assignee
    if(owner && (desk.meta.assignee_type!=='User'||!await human(owner.id))) throw Error('Invalid assignment')
    return owner?.id??null
  }
  async function noteAt(c,id) {
    const {payload}=await read(route(c)+'/messages')
    const m=payload.find(v=>v.id===id)
    if(!m || m.private!==true || m.message_type!==1 || m.conversation_id!==c ||
       m.inbox_id!==inboxId || m.sender?.type!=='user' || !m.sender.name ||
       typeof m.content!=='string'||!/^@Support Lab[\s,:]/i.test(m.content.trim())) return
    const assignee=await assignment(c)
    if(!assignee || m.sender.id!==assignee) return
    return {id,private:true,direction:'outgoing',senderType:'user',name:m.sender.name,
            assignee,staffId:m.sender.id,text:m.content}
  }
  async function assist(c,{auth,id,question}) {
    const identity=async()=>{
      if(!auth) return noteAt(c,id)
      const profile=await read('profile',auth)
      if(!await human(profile.id)) return
      const owner=await assignment(c,auth)
      if(!owner) return
      return {owner,staffId:profile.id}
    }
    const actor=await identity()
    if(!actor) return
    const input=await context(c)
    const guide=await reader.publishedGuide('lab','en',question??actor.text)
    if(!guide) return
    const text=await generate({...input,guide:guide.text,message:id??input.history.at(-1)?.id,
      ...(auth?{copilot:actor.staffId,question}:{note:actor})})
    if(typeof text!=='string'||!text.trim()||text.trim()==='NO_REPLY'||/<[^>]+>|tool_calls|function_calls/i.test(text)) return
    if(JSON.stringify(input)!==JSON.stringify(await context(c))||
       JSON.stringify(actor)!==JSON.stringify(await identity())) return
    if(auth) return text
    const result=await read(route(c)+'/messages',admin,{
      message_type:'outgoing',private:true,content_type:'text',content:'Support Lab · Private draft\n'+text
    })
    if(result.private!==true||result.conversation_id!==c) throw Error('Receipt')
    console.log('Local owner draft',c,id,result.id)
  }
  return {assignment,mention:(c,id)=>assist(c,{id}),ask:(c,question,auth)=>assist(c,{auth,question})}
}
