import {toast} from 'sonner'
import { useState, useRef, useEffect } from 'react'
import { ArrowUp, CheckCheck, CircleCheck, CircleDot, Inbox, PanelLeft, Paperclip, RotateCcw, Search, SquarePen, X } from 'lucide-react'
import { Page } from '@/components/page'
import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/_authenticated/support')({component:Support})

type Message = { text:string; time:number; staff?:string; files?:File[] }
type Request = { id:number; subject:string; resolved:boolean; messages:Message[] }
function sampleRequests():Request[] {
  const ago=(minutes:number,text:string,staff?:string)=>({time:Date.now()-minutes*60000,text,staff})
  return [
    {id:1042,subject:'Connecting my laptop',resolved:false,messages:[
      ago(42,'I paired my work laptop with Barnacle, but I can only see my Studio Mac under Systems. Did I miss a step?'),
      ago(34,'Hi! Can you check which agent is selected at the top of Systems? Each agent has its own list of paired devices.','Maya'),
      ago(19,'That was it. The laptop is under Scout. Can I use it with both agents?'),
      ago(6,'Yes. Keep the connection to Scout and pair the laptop again with Barnacle selected. You should then see it under both agents.','Maya')
    ]},
    {id:1041,subject:'December invoice',resolved:false,messages:[
      ago(1520,'Can you help me find a copy of our December invoice?'),
      ago(240,'Of course. Are you looking for the workspace subscription or the extra usage charges?','Alex')
    ]},
    {id:1038,subject:'Restore a backup',resolved:true,messages:[
      ago(4400,'Where can I check when Luna was last backed up?'),
      ago(4380,'Open Agents and select the backup icon on Luna’s card to see the most recent backup.','Maya'),
      ago(4375,'Found it, thank you!')
    ]},
    {id:1035,subject:'Update billing email',resolved:true,messages:[
      ago(8800,'Can our finance team receive invoices directly?'),
      ago(8790,'Yes, you can change the invoice recipient in Billing settings.','Alex')
    ]}
  ]
}
function stamp(time:number) {
  const d=new Date(time)
  return d.toDateString()===new Date().toDateString()?d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}):d.toLocaleDateString([],{month:'short',day:'numeric'})
}
export function Support(){
  const [tickets,setTickets]=useState(sampleRequests)
  const [selected,select]=useState<number|null>(tickets[0].id)
  const [compact,collapse]=useState(false)
  const [peek,reveal]=useState(false)
  const timer=useRef<number | undefined>(undefined)
  function hold(){window.clearTimeout(timer.current)}
  function leave(){hold();timer.current=window.setTimeout(()=>reveal(false),180)}
  function pin(){hold();collapse(false);reveal(false)}
  useEffect(()=>{
    function enter(){hold();if(compact)reveal(true)}
    window.addEventListener('support-peek',enter)
    window.addEventListener('support-leave',leave)
    window.addEventListener('support-open',pin)
    return ()=>{
      hold()
      window.removeEventListener('support-peek',enter)
      window.removeEventListener('support-leave',leave)
      window.removeEventListener('support-open',pin)
    }
  },[compact])
  const [filter,setFilter]=useState('All')
  const [query,search]=useState('')
  const [subject,title]=useState('')
  const [drafts,save]=useState<Record<number,{text:string;files:File[]}>>({})
  const log=useRef<HTMLDivElement>(null)
  const input=useRef<HTMLInputElement>(null)
  const list=tickets.filter(t=>(filter==='All'||t.resolved===(filter==='Resolved')) &&
    [t.subject,'#'+t.id,...t.messages.map(m=>m.text)].some(value=>value.toLowerCase().includes(query.trim().toLowerCase())))
  const ticket=selected===null?undefined:list.find(t=>t.id===selected)??list[0]
  const id=ticket?.id??0
  const draft=drafts[id]??{text:'',files:[]}
  const edit=(patch:Partial<typeof draft>)=>save({...drafts,[id]:{...draft,...patch}})
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight},[id,ticket?.messages.length])
  function show(next:number|null){search('');setFilter('All');select(next)}
  function update(next:Request){
    setTickets([next,...tickets.filter(t=>t.id!==next.id)])
    show(next.id)
  }
  const ready=!!(draft.text.trim()||draft.files.length) && !!(ticket||subject.trim())
  function send(){
    if(!ready)return
    const current=ticket??{id:Math.max(...tickets.map(t=>t.id))+1,subject:subject.trim(),resolved:false,messages:[]}
    update({...current,messages:[...current.messages,{...draft,text:draft.text.trim(),time:Date.now()}]})
    edit({text:'',files:[]})
    if(!ticket)toast.success("Request created in preview")
    if(!ticket)title('')
  }
  return <Page fluid title="Support" contentClassName="oc-customize">
    <div className="oc-workspace helpdesk" data-compact={compact} data-peek={peek}>
      <aside id="support-sidebar" onPointerEnter={hold} onPointerLeave={leave}>
        <header><strong>Support</strong><button className="oc-fold" aria-label={compact?'Pin support sidebar':'Collapse support sidebar'} onClick={()=>compact?pin():collapse(true)}><PanelLeft/></button></header>
        <nav><button aria-pressed={selected===null} onClick={()=>show(null)}><SquarePen/>New request</button></nav>
        <label><Search/><input aria-label="Search requests" type="search" placeholder="Search requests…" value={query} onChange={e=>{search(e.target.value);select(-1)}}/></label>
        <div className="request-tabs">{['All','Open','Resolved'].map(f=><button key={f} aria-pressed={filter===f} onClick={()=>{setFilter(f);select(-1)}}>{f}</button>)}</div>
        <nav className="request-list" aria-label="Requests">
          {list.map(t=><button key={t.id} aria-pressed={id===t.id} onClick={()=>select(t.id)}>
            {t.resolved?<CircleCheck aria-label="Resolved"/>:<CircleDot aria-label="Open"/>}
            <span>{t.subject}<small>#{t.id} · {stamp(t.messages.at(-1)!.time)}</small></span>
          </button>)}
          {!list.length && <p>No matching requests</p>}
        </nav>
      </aside>
      <div className="oc-content"><section>
        <header>
          <div><h2>{ticket?.subject??(selected===null?'New request':'Support')}</h2>
            <small>{ticket&&<>#{id} · {ticket.resolved?'Resolved':'Open'} · </>}Local preview</small>
          </div>
          {ticket&&<button className="request-state" onClick={()=>{update({...ticket,resolved:!ticket.resolved});toast.success(ticket.resolved?'Request reopened':'Request resolved')}}>
            {ticket.resolved?<><RotateCcw/>Reopen</>:<><CheckCheck/>Resolve</>}
          </button>}
        </header>
        {ticket?<div className="request-log" ref={log} role="log" aria-label="Conversation">
          {ticket.messages.map((m,i)=><article key={i} data-mine={!m.staff}>
            {m.staff&&<span className="people-face" data-person={m.staff==='Maya'?2:1}>{m.staff[0]}</span>}
            <div><small>{m.staff?m.staff+' · Arc Forge':'You'} <time>{stamp(m.time)}</time></small>
            <p>{m.text}{m.files?.map((f,j)=><span key={j}><Paperclip/>{f.name}</span>)}</p></div>
          </article>)}
        </div>:selected===null?<input aria-label="Subject" className="request-title" placeholder="Subject" value={subject} onChange={e=>title(e.target.value)}/>:<div className="request-empty"><Inbox/>No matching requests</div>}
        {ticket?.resolved?<footer><CircleCheck/>This request is resolved</footer>:(ticket||selected===null)&&
          <form onSubmit={e=>{e.preventDefault();send()}}>
            <textarea aria-label="Message" placeholder={ticket?'Reply to Arc Forge…':'How can we help?'} value={draft.text} onChange={e=>edit({text:e.target.value})} onKeyDown={e=>{if((e.metaKey||e.ctrlKey)&&e.key==='Enter'){e.preventDefault();send()}}}/>
            {draft.files.map((f,i)=><button key={i} type="button" aria-label={'Remove '+f.name} onClick={()=>edit({files:draft.files.filter((_,j)=>j!==i)})}>{f.name}<X/></button>)}
            <div><input hidden multiple type="file" ref={input} onChange={e=>{edit({files:[...draft.files,...Array.from(e.target.files??[])]});e.target.value=''}}/>
              <button type="button" aria-label="Attach files" onClick={()=>input.current?.click()}><Paperclip/></button>
              <button disabled={!ready} aria-label={ticket?'Send reply':'Create request'}>{!ticket&&'Create request'}<ArrowUp/></button>
            </div>
          </form>}
      </section></div>
    </div>
  </Page>
}
