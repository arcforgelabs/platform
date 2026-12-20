import { useEffect, useRef, useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { Activity, Check, ChevronRight, Clock3, ListFilter, MessageCircle, PanelLeft, Search } from 'lucide-react'
import {previewHosts} from 'arc-preview-build-card'
import { previewAgentChoices, useAgentScope } from '@/features/onboarding/agent-setup'
import { readPalette } from 'arc-preview-build-card'
import { Page } from '@/components/page'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { useMe } from '@/lib/api'
import { Users, UserPlus, Trash2, ChevronsUpDown } from 'lucide-react'
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuRadioGroup, DropdownMenuRadioItem } from '@/components/ui/dropdown-menu'
import { Dialog, DialogContent, DialogTitle, DialogDescription } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { toast } from 'sonner'

export const Route = createFileRoute('/_authenticated/people')({
  validateSearch: (search:Record<string,unknown>) => ({
    view: search.view==='activity' ? 'activity' as const : undefined,
    agent: typeof search.agent==='string' ? search.agent : undefined,
  }),
  component: People,
})

const people = ['Preview owner','Alex Chen','Maya Patel']
const ranges = ['Last 24 hours','Last 7 days','Last 30 days','All time']
const sessions = [
  [0,0,'Barnacle','crimson','Morning briefing','Collected the overnight updates and highlighted two items for review.',true],
  [0,0,'Scout','cryptid','Check service health','All monitored services responded.',true],
  [0,1,'Luna','selene','Prepare the weekly summary','Reviewing the latest project notes.',false,true],
  [1,0,'Puddle','rubberduck','Plan the next release','Grouped the remaining tasks by owner and proposed a release schedule.'],
  [1,1,'Scout','cryptid','Review customer feedback','Summarized the most frequent requests from this week.'],
  [3,0,'Barnacle','crimson','Organize the support queue','Flagged three conversations for follow-up.'],
  [5,2,'Zephyr','balloon','Update the launch checklist','Added the remaining design reviews and accessibility checks.'],
  [6,0,'Puddle','rubberduck','Draft onboarding notes','Prepared a short guide for new collaborators.'],
  [12,2,'Luna','selene','Review project milestones','Collected progress from the last sprint.'],
  [42,1,'Scout','cryptid','Archive completed tasks','Organized completed work by project.']
] as const
const activity = sessions.map(([days,person,agent,avatar,title,summary,auto=false,running=false]) =>
  ({ days, person, agent, avatar, title, summary, auto, running }))

function dateLabel(days:number,short=false) {
  const day = new Date()
  day.setDate(day.getDate()-days)
  if(!short && days<2) return days ? 'Yesterday' : 'Today'
  return day.toLocaleDateString('en-AU',{day:'numeric',month:short?'short':'long',year:short?undefined:'numeric'})
}
function Face({index}:{index:number}) {
  return <span className="people-face" data-person={index} aria-hidden>{people[index].split(' ').map(w=>w[0]).join('')}</span>
}
function SessionRow({item}:{item:typeof activity[number]}) {
  const id='example-'+item.agent.toLowerCase()
  const agent=previewAgentChoices().find(a=>a.id===id)
  return <article className="people-row">
    <Face index={item.person}/>
    <div><strong>{item.title}</strong>
      <small>{people[item.person]} <img alt="" src={'/lobsterdex/'+readPalette(id,item.avatar)+'.svg'}/>{agent?.name || item.agent}</small>
      <p>{item.summary}</p>
    </div>
    <small>{item.running?'Running':item.days?item.days+'d ago':'Today'}</small>
  </article>
}
const gatewayRoles = {guest:'Guest',viewer:'Viewer',operator:'Operator',admin:'Admin'} as const
type GatewayRole = keyof typeof gatewayRoles
type Member = {
  email:string
  name:string
  role:'owner'|GatewayRole
  access:'selected'|'default'
  ids:string[]
  gatewayRoles?:Record<string,GatewayRole>
}
const roleNames={owner:'Owner',...gatewayRoles}
const accessNames={default:'All',selected:'Restricted'}
const samples:Member[]=[
  {name:people[1],email:'alex@example.test',role:'admin',access:'selected',ids:['example-scout','example-luna'],gatewayRoles:{'example-scout':'admin'}},
  {name:people[2],email:'maya@example.test',role:'operator',access:'selected',ids:['example-zephyr','example-luna']}
]
function loadMembers(storageKey:string):Member[]{
    try {
      const saved=JSON.parse(localStorage.getItem(storageKey)??'null')
      if(Array.isArray(saved))return saved.map(m=>{
        if(m.role==='member')m.role='operator'
        if(m.access==='none')return {...m,access:'selected',ids:[]}
        const legacy:Record<string,GatewayRole>={read:'viewer',operate:'operator',administer:'admin'}
        const roles=Object.fromEntries(Object.entries(m.gatewayRoles??{}).map(([id,role])=>[id,legacy[String(role)]??role]))
        if(m.access==='read'||(m.access==='all'&&(m.role==='admin'||Object.values(roles).includes('admin')))){
          const ids=previewAgentChoices().map(a=>a.id)
          return {...m,access:'selected',ids,gatewayRoles:m.access==='read'?Object.fromEntries(ids.map(id=>[id,'viewer'])):roles}
        }
        return {...m,access:m.access==='all'?'default':m.access,gatewayRoles:m.access==='selected'?roles:undefined}
      })
    } catch {}
    return samples
}
function Members({storageKey,self,members,setMembers}:{storageKey:string;self:Member;members:Member[];setMembers:(list:Member[])=>void}){
  const [draft,edit]=useState<Member|null>(null)
  const [remove,confirm]=useState(false)
  const [error,report]=useState('')
  const choices=previewAgentChoices()
  const agents=previewHosts.map(host=>({
    ...choices.find(a=>a.id===host.id)!,
    name:choices.filter(a=>host.members.some(m=>m.id===a.id)).map(a=>a.name).join(' + '),
    gateway:host.gatewayId,
    id:host.members.length>1?host.gatewayId:host.id
  }))
  const list=[self,...members.filter(m=>m.email!==self.email)]
  const [original,setOriginal]=useState('')
  function start(m?:Member){
    setOriginal(m?.email??'')
    edit(m??{name:'',email:'',role:'operator',access:'default',ids:[]})
    confirm(false)
    report('')
  }
  function save(){
    if(!draft)return
    const email=draft.email.trim().toLowerCase()
    if(!original&&list.some(m=>m.email.toLowerCase()===email))return report('This login already belongs to the organisation.')
    const roles:Record<string,GatewayRole>={}
    for(const agent of agents){
      if(draft.access==='selected'&&draft.ids.includes(agent.id)){
        roles[agent.id]=draft.gatewayRoles?.[agent.id]??'operator'
      }
    }
    const updated:Member={role:draft.role,access:draft.access,gatewayRoles:draft.access==='selected'?roles:undefined,email,name:draft.name.trim()||email.split('@')[0],ids:draft.access==='selected'?Object.keys(roles):[]}
    const next=remove?members.filter(m=>m.email!==original):original?members.map(m=>m.email===original?updated:m):[...members,updated]
    try{localStorage.setItem(storageKey,JSON.stringify(next))}catch{return report('Could not save changes in this browser.')}
    setMembers(next)
    edit(null)
    toast.success(remove?'Member removed':original?'Access updated':'Member added')
  }
  return <section className="members">
    <header className="oc-heading"><div><h2>Members</h2><p>Manage organisation roles and computer access. Preview changes stay in this browser.</p></div>
      <Button onClick={()=>start()}><UserPlus/>Add member</Button>
    </header>
    <div className="member-list">
      <div className="member-line member-labels"><span>Member</span><span>Role</span><span>Computer access</span></div>
      {list.map(m=>{
        const allowed=agents.filter(a=>m.ids.includes(a.id))
        return <div key={m.email} className="member-line">
          <div className="member-login"><span className="people-face" data-person={people.indexOf(m.name)}>{m.name.split(/\s+/).slice(0,2).map(w=>w[0]).join('').toUpperCase()}</span>
            <div><strong>{m.name}{m===self?' (you)':''}</strong><small>{m.email}</small></div>
          </div>
          <span>{roleNames[m.role]}</span>
          <div className="member-agents">{m.access!=='selected'?accessNames[m.access]:allowed.length?allowed.map(a=><span key={a.id}><img alt="" src={'/lobsterdex/'+readPalette(a.id,a.palette)+'.svg'}/>{a.name}</span>):'No computers'}</div>
          {m!==self&&m.role!=='owner'&&<Button variant="outline" size="sm" aria-label={'Manage '+m.name} onClick={()=>start(m)}>Manage</Button>}
        </div>
      })}
    </div>
    <Dialog open={!!draft} onOpenChange={v=>{if(!v)edit(null)}}>
      {draft&&<DialogContent className={remove?'member-modal':'member-modal member-editor'}>
        <DialogTitle>{remove?'Remove member?':original?'Manage access':'Add member'}</DialogTitle>
        <DialogDescription>{remove?draft.email+' will lose access to this organisation and all its agents.':original?draft.name+' · '+draft.email:'Use a sample login. No email will be sent.'}</DialogDescription>
        <form onSubmit={e=>{e.preventDefault();save()}}>
          {!remove&&<>
            {!original&&<><label>Email address<Input type="email" required placeholder="name@example.com" value={draft.email} onChange={e=>{report('');edit({...draft,email:e.target.value})}}/></label>
            <label>Name (optional)<Input value={draft.name} maxLength={80} onChange={e=>edit({...draft,name:e.target.value})}/></label></>}
            <fieldset><legend>Organisation role</legend>
              <div className="member-options">{(['admin','operator','viewer','guest'] as const).map(role=><button type="button" key={role} aria-pressed={draft.role===role} onClick={()=>edit({...draft,role})}>{roleNames[role]}</button>)}</div>
              <p className={draft.role==='admin'?'':'invisible'}>Admins can manage members and their permissions.</p>
            </fieldset>
            <fieldset><legend>Computer access</legend>
              <div className="member-options">{(['default','selected'] as const).map(access=><button type="button" key={access} aria-pressed={draft.access===access} onClick={()=>{
                report('')
                if(access==='selected'&&!draft.gatewayRoles&&draft.access==='default'){
                  const ids=agents.map(a=>a.id)
                  const role=draft.role==='owner'?'admin':draft.role
                  edit({...draft,access,ids,gatewayRoles:Object.fromEntries(ids.map(id=>[id,role]))})
                }else edit({...draft,access})
              }}>{accessNames[access]}</button>)}</div>
              <p>{draft.access==='default'?roleNames[draft.role]+' access to all current and future computers and their agents.':'Each role covers the computer, its agents and paired devices. Leave all set to None for organisation access only.'}</p>
            </fieldset>
            {draft.access==='selected'&&<fieldset>
              <legend className="sr-only">Gateway roles</legend>
              <div className="member-gateways">{agents.map(a=>{
                const level=draft.ids.includes(a.id)?(draft.gatewayRoles?.[a.id]??'operator'):'none'
                const label=level==='none'?'None':gatewayRoles[level]
                return <div className="member-gateway" key={a.id}>
                  <img alt="" src={'/lobsterdex/'+readPalette(a.id,a.palette)+'.svg'}/>
                  <span>{a.name}<small className="block text-muted-foreground">{a.gateway}</small></span>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button type="button" variant="ghost" size="sm" data-level={level} aria-label={a.name+' gateway role: '+label}>{label}<ChevronsUpDown/></Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuRadioGroup value={level} onValueChange={value=>{
                        const ids=draft.ids.filter(id=>id!==a.id)
                        const roles={...draft.gatewayRoles}
                        if(value==='none')delete roles[a.id]
                        else if(Object.hasOwn(gatewayRoles,value)){
                          ids.push(a.id)
                          roles[a.id]=value as GatewayRole
                        }
                        edit({...draft,ids,gatewayRoles:roles})
                      }}>
                        <DropdownMenuRadioItem value="none">None</DropdownMenuRadioItem>
                        {Object.entries(gatewayRoles).map(([id,name])=><DropdownMenuRadioItem key={id} value={id}>{name}</DropdownMenuRadioItem>)}
                      </DropdownMenuRadioGroup>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
              })}</div>
            </fieldset>}
          </>}
          {error&&<p role="alert">{error}</p>}
          <footer>
            {original&&!remove&&<Button type="button" variant="ghost" className="mr-auto text-destructive" onClick={()=>{report('');confirm(true)}}><Trash2/>Remove</Button>}
            <Button type="button" variant="outline" onClick={()=>remove?confirm(false):edit(null)}>Cancel</Button>
            <Button type="submit" variant={remove?'destructive':'default'}>{remove?'Remove member':original?'Save changes':'Add member'}</Button>
          </footer>
        </form>
      </DialogContent>}
    </Dialog>
  </section>
}
function People(){
  const me=useMe().data
  const account=me?.accounts?.[0]
  const canManage=account?.role==='owner'||account?.role==='admin'
  const navigate=Route.useNavigate()
  const {view}=Route.useSearch()
  const managing=canManage&&view!=='activity'
  function setManage(showMembers:boolean){
    navigate({search:{view:showMembers?undefined:'activity',agent:new URLSearchParams(location.search).get('agent')??undefined}})
  }
  const storageKey='preview-members:'+account?.id
  const [saved,setSaved]=useState<{key:string;list:Member[]}|null>(null)
  const members=saved?.key===storageKey?saved.list:loadMembers(storageKey)
  const [person,pick]=useState(-1)
  const [query,search]=useState('')
  const [range,choose]=useState(1)
  const [current,showCurrent]=useState(false)
  const [compact,collapse]=useState(false)
  const [peek,reveal]=useState(false)
  const timer=useRef<number | undefined>(undefined)
  function hold(){window.clearTimeout(timer.current)}
  function leave(){hold();timer.current=window.setTimeout(()=>reveal(false),180)}
  function pin(){hold();collapse(false);reveal(false)}
  useEffect(()=>{
    function enter(){hold();if(compact)reveal(true)}
    window.addEventListener('people-peek',enter)
    window.addEventListener('people-leave',leave)
    window.addEventListener('people-open',pin)
    return ()=>{hold();window.removeEventListener('people-peek',enter);window.removeEventListener('people-leave',leave);window.removeEventListener('people-open',pin)}
  },[compact])
  const days=[1,7,30,Math.max(...activity.map(a=>a.days))+1][range]
  const agents=previewAgentChoices()
  const scope=useAgentScope(agents,()=>{pick(-1);search('')})
  const scoped=activity.filter(a=>!scope.id || 'example-'+a.agent.toLowerCase()===scope.id)
  const included=(i:number)=>scoped.some(a=>a.person===i)
  const rows=scoped.filter(a=>(person===-1||a.person===person) && (current?a.running:a.days<days) && a.title.toLowerCase().includes(query.trim().toLowerCase()))
  const dates=[...new Set(rows.map(a=>a.days))]
  const counts=Array.from({length:days},(_,i)=>rows.filter(a=>a.days===days-i-1).length)
  const max=Math.max(1,...counts)
  const filter=<PopoverContent className="sys-filter" align="end" sideOffset={0} collisionPadding={8}>
    <small>People</small>
    <button aria-pressed={person===-1} onClick={()=>pick(-1)}>Everyone{person===-1 && <Check size={15} strokeWidth={1.75}/>}</button>
    <hr/>
    {people.map((name,i)=><button key={name} aria-pressed={person===i} onClick={()=>pick(i)}>
      {name}{person===i && <Check size={15} strokeWidth={1.75}/>}
    </button>)}
  </PopoverContent>
  return <Page fluid title="People" contentClassName="oc-customize">
    <div className="oc-workspace people" data-compact={compact} data-peek={peek}>
      <aside id="people-sidebar" onPointerEnter={hold} onPointerLeave={leave}>
        <header><strong>People</strong>{!managing&&<>{scope.picker}
          <Popover><PopoverTrigger aria-label="Filter people"><ListFilter/></PopoverTrigger>{filter}</Popover></>}
          <button className="oc-fold" aria-label={compact?'Pin People sidebar':'Collapse People sidebar'} onClick={()=>compact?pin():collapse(true)}><PanelLeft/></button>
        </header>
        <nav aria-label="People">
          {canManage&&<button aria-pressed={managing} onClick={()=>setManage(true)}><Users/>Members</button>}
          <button aria-pressed={!managing&&person===-1} onClick={()=>{setManage(false);pick(-1)}}><Activity/>Activity</button>
          <h3>Online</h3>
          {people.map((name,i)=>included(i) && (!i||members.some(m=>m.email===samples[i-1].email)) && <button key={name} aria-pressed={!managing&&person===i} onClick={()=>{setManage(false);pick(i)}}>
            <Face index={i}/>{name}<small><MessageCircle/>{scoped.filter(a=>a.person===i).length}</small>
          </button>)}
        </nav>
      </aside>
      <div className="oc-content" key={String(managing)}>{managing&&me&&account?<Members key={account.id} storageKey={storageKey} members={members} setMembers={list=>setSaved({key:storageKey,list})} self={{email:me.email,name:me.name||me.email,role:account.role==='member'?'operator':account.role,access:'default',ids:[]}}/>:<section className="people-activity">
        <div className="oc-heading"><div><h2>Activity</h2><p>Recent sessions {scope.id?'with '+agents.find(a=>a.id===scope.id)?.name:'across your agents'}. <span>Sample data</span></p></div></div>
        <div className="people-tabs">{['Sessions','Current work'].map((label,i)=><button key={label} aria-pressed={current===!!i} onClick={()=>showCurrent(!!i)}>{label}</button>)}</div>
        <div className="people-tools">
          <label><Search size={15}/><input type="search" aria-label="Search session titles" placeholder="Search session titles…" value={query} onChange={e=>search(e.target.value)}/></label>
          {!current && <div>{ranges.map((label,i)=><button key={label} aria-pressed={range===i} onClick={()=>choose(i)}>{label}</button>)}</div>}
          <Popover><PopoverTrigger aria-label="Choose people" className="people-avatars">{people.map((name,i)=>included(i) && (person===-1||person===i)&&<Face key={name} index={i}/>)}</PopoverTrigger>{filter}</Popover>
        </div>
        {!current && <div className="people-chart">
          <header><Activity size={15}/><strong>Sessions by last activity</strong>{ranges[range]}
            <span>{rows.length} {rows.length===1?'session':'sessions'} · {new Set(rows.map(a=>a.person)).size} {new Set(rows.map(a=>a.person)).size===1?'person':'people'} · {rows.filter(a=>a.running).length} running now</span>
          </header>
          <div className="people-bars">{counts.map((n,i)=><div key={i} title={dateLabel(days-i-1)+ ' · '+n+' sessions'} style={{height:(n/max*100)+'%'}}>{n>0 && n===max && <span>{n}</span>}</div>)}</div>
          <footer>{days>1&&<span>{dateLabel(days-1,true)}</span>}{days>2&&<span>{dateLabel(Math.floor(days/2),true)}</span>}{dateLabel(0,true)}</footer>
        </div>}
        {!rows.length && <p className="people-empty">{query?'No matching sessions.':current?'No work running right now.':'No sessions in this period.'}</p>}
        {dates.map(day=>{
          const group=rows.filter(a=>a.days===day)
          const automated=group.filter(a=>a.auto)
          return <section className="people-day" key={day}><h3>{dateLabel(day)}</h3>
            {!!automated.length && <details><summary><Clock3 size={18}/>{automated.length} automation {automated.length===1?'session':'sessions'}<ChevronRight size={16}/></summary>
              {automated.map(a=><SessionRow item={a} key={a.title}/>)}</details>}
            <div>{group.filter(a=>!a.auto).map(a=><SessionRow item={a} key={a.title}/>)}</div>
          </section>
        })}
      </section>}</div>
    </div>
  </Page>
}
