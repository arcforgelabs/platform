import {useEffect,useRef,useState,useSyncExternalStore} from 'react'
import {Inbox,AlertCircle,TriangleAlert,Clock3,X,Settings,ChevronRight} from 'lucide-react'
import {toast} from 'sonner'
import {Popover,PopoverContent,PopoverTrigger} from '@/components/ui/popover'
import {SidebarMenuButton,SidebarMenuItem,useSidebar} from '@/components/ui/sidebar'
import {useMe,useClaws} from '@/lib/api'
import {connectionIssues,subscribeHealth} from 'arc-preview-build-card'

const categories=['All','Approvals','Mentions','System']
type Issue=ReturnType<typeof connectionIssues>[number]
function severity(item:Issue) {
  return item.state==='updating'?'info':item.state==='unknown'||item.state==='stale'||item.state==='disabled'?'warning':'error'
}
export function NotificationsButton(){
  const {isMobile}=useSidebar()
  const {data:me}=useMe()
  const preview=me?.accounts?.[0]?.id==='c7k2mq' && me.email==='owner@example.test'
  const {data:claws}=useClaws()
  const snapshot=useSyncExternalStore(subscribeHealth,()=>JSON.stringify(connectionIssues(preview,claws)))
  const items:Issue[]=JSON.parse(snapshot)
  const previous=useRef<{preview:boolean;items:Issue[]}|undefined>(undefined)
  const dismissKey='inbox-dismissed:'+me?.accounts?.[0]?.id+':'+me?.email
  const [dismissed,hide]=useState<Record<string,string>>({})
  useEffect(()=>{
    try{hide(JSON.parse(sessionStorage.getItem(dismissKey)||'{}')??{})}catch{hide({})}
  },[dismissKey])
  const [tab,select]=useState('All')
  const [open,setOpen]=useState(false)
  useEffect(()=>{
    if(!me || !claws)return
    const prior=previous.current
    previous.current={preview,items}
    if(!prior || prior.preview!==preview)return
    const changed=new Set<string>()
    for(const item of items){
      const old=prior.items.find(i=>i.id===item.id)
      if(old?.state===item.state && old.stamp===item.stamp)continue
      changed.add(item.id)
      toast[severity(item)](item.label,{id:item.id,description:item.name,position:'top-right',
        action:item.href?{label:'Details',onClick:()=>location.assign(item.href)}:undefined})
    }
    for(const old of prior.items)if(!items.some(i=>i.id===old.id)){
      changed.add(old.id)
      toast.success(old.state==='updating'?'Update complete':'Connection restored',{id:old.id,description:old.name,position:'top-right'})
    }
    if(changed.size){
      const next=Object.fromEntries(Object.entries(dismissed).filter(([key])=>!changed.has(key)))
      hide(next)
      try{sessionStorage.setItem(dismissKey,JSON.stringify(next))}catch{}
    }
  },[snapshot,preview,!!me,!!claws])
  const visible=items.filter(i=>dismissed[i.id]!==i.state+i.stamp)
  const shown=tab==='All'||tab==='System'?visible:[]
  const count=visible.length
  function dismiss(rows:Issue[]){
    const next={...dismissed,...Object.fromEntries(rows.map(i=>[i.id,i.state+i.stamp]))}
    hide(next)
    try{sessionStorage.setItem(dismissKey,JSON.stringify(next))}catch{}
    rows.forEach(i=>toast.dismiss(i.id))
  }
  return <SidebarMenuItem>
    <Popover open={open} onOpenChange={value=>{setOpen(value);if(value)select('All')}}>
      <PopoverTrigger asChild>
        <SidebarMenuButton className="af-inbox-trigger" tooltip="Inbox" aria-label={count+(count===1?' notification':' notifications')} aria-expanded={open}>
          <Inbox/><span>Inbox</span>{count>0&&<b>{count}</b>}
        </SidebarMenuButton>
      </PopoverTrigger>
      <PopoverContent className="af-inbox" side={isMobile?"top":"right"} align={isMobile?"start":"end"} sideOffset={10} collisionPadding={8} aria-label="Inbox">
        <header><strong>Inbox</strong><a href="/settings/notifications" aria-label="Notification settings"><Settings/></a>
          <button aria-label="Close inbox" onClick={()=>setOpen(false)}><X/></button></header>
        <nav aria-label="Inbox categories">{categories.map(t=><button key={t} aria-pressed={t===tab} onClick={()=>select(t)}>{t}</button>)}</nav>
        <div className="af-issues">{shown.length?shown.map(item=>{
          const Icon=severity(item)==='info'?Clock3:severity(item)==='warning'?TriangleAlert:AlertCircle
          const content=<><Icon data-tone={severity(item)}/><span>{item.label}<small>{item.name}</small></span></>
          return <div key={item.id}>{item.href?<a href={item.href}>{content}<ChevronRight/></a>:<div>{content}</div>}
            <button aria-label={'Dismiss '+item.name+' '+item.label} onClick={()=>dismiss([item])}><X/></button></div>
        }):<div className="af-empty"><Inbox/>{tab==='All'?'No requests or alerts yet.':'No '+tab.toLowerCase()+(tab==='System'?' alerts':'')+' yet.'}</div>}</div>
        {shown.length>0&&<footer><button onClick={()=>dismiss(shown)}>Dismiss shown</button></footer>}
      </PopoverContent>
    </Popover>
  </SidebarMenuItem>
}
