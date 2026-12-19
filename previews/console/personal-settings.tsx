import {useState, type ReactNode} from 'react'
import {Link} from '@tanstack/react-router'
import {useQueryClient} from '@tanstack/react-query'
import {Pencil, ChevronsUpDown, Check, Copy} from 'lucide-react'
import {useMe, type Me} from '@/lib/api'
import {useTheme} from '@/context/theme-provider'
import {useSidebar} from '@/components/ui/sidebar'
import {Button} from '@/components/ui/button'
import {Input} from '@/components/ui/input'
import {Switch} from '@/components/ui/switch'
import {Dialog,DialogContent,DialogTitle,DialogDescription} from '@/components/ui/dialog'
import {DropdownMenu,DropdownMenuContent,DropdownMenuTrigger,DropdownMenuRadioGroup,DropdownMenuRadioItem} from '@/components/ui/dropdown-menu'
import {toast} from 'sonner'

function isExample(me?:Me){
  return me?.email==='owner@example.test' && me.accounts?.[0]?.id==='c7k2mq'
}
function PersonalPage({title,description,children}:{title:string;description:string;children:ReactNode}){
  return <div className="sec-page personal-page">
    <header><h1>{title}</h1><span>Preview</span></header>
    <p>{description}</p>
    {children}
  </div>
}
function Detail({label,hint,children}:{label:string;hint:string;children:ReactNode}){
  return <div className="sec-row">
    <div className="sec-copy"><strong>{label}</strong><small>{hint}</small></div>
    <div className="personal-value">{children}</div>
  </div>
}
function EditableName({organisation=false}:{organisation?:boolean}){
  const me=useMe().data!
  const org=me.accounts![0]
  const client=useQueryClient()
  const key='preview-profile:'+org.id+':'+(organisation?'org':me.email)
  const label=organisation?'Organisation name':'Name'
  const [name,rename]=useState(()=>{
    const current=organisation?org.name:me.name
    try{return localStorage.getItem(key)||current}catch{return current}
  })
  const [draft,edit]=useState<string|null>(null)
  const canEdit=!organisation||org.role==='owner'||org.role==='admin'
  const next=draft?.trim()??''
  function save(){
    if(!canEdit||!next||next===name)return
    try{localStorage.setItem(key,next)}catch{return toast.error('Could not save this preview in your browser.')}
    client.setQueryData<Me>(['me'],user=>user&& (organisation?
      {...user,accounts:user.accounts?.map(a=>a.id===org.id?{...a,name:next}:a)}:
      {...user,name:next,firstName:next.split(/\s+/)[0]}))
    rename(next)
    edit(null)
  }
  return <Detail label={label} hint={organisation?'The name everyone in your organisation sees.':'The name associated with your account.'}>
    <span>{name}</span>
    {canEdit&&<button aria-label={'Edit '+label.toLowerCase()} onClick={()=>edit(name)}><Pencil/></button>}
    <Dialog open={draft!==null} onOpenChange={open=>{if(!open)edit(null)}}>
      <DialogContent className="sm:max-w-md">
        <DialogTitle>Edit {label.toLowerCase()}</DialogTitle>
        <DialogDescription>Preview changes stay in this browser.</DialogDescription>
        <form onSubmit={e=>{e.preventDefault();save()}}>
          <label className="grid gap-2 text-sm">{label}<Input autoFocus required maxLength={organisation?60:120} value={draft??''} onChange={e=>edit(e.target.value)}/></label>
          <div className="mt-6 flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={()=>edit(null)}>Cancel</Button>
            <Button disabled={!next||next===name}>Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  </Detail>
}
export function SettingsGeneral(){
  const me=useMe()
  if(me.isPending)return null
  if(!isExample(me.data))return <LiveGeneral/>
  return <GeneralPreview/>
}
function GeneralPreview(){
  const org=useMe().data!.accounts![0]
  const {mode,setMode}=useTheme()
  const {open,setOpen,isMobile}=useSidebar()
  const modes={system:'System',light:'Light',dark:'Dark'}
  const [copied,setCopied]=useState(false)
  async function copy(){
    try{
      await navigator.clipboard.writeText(org.id)
      setCopied(true)
      window.setTimeout(()=>setCopied(false),1600)
    }catch{toast.error('Copy the organisation ID manually.')}
  }
  return <PersonalPage title="General" description="Manage your organisation and console preferences.">
    <h2>Organisation</h2>
    <EditableName organisation/>
    <Detail label="Organisation ID" hint="Use this ID when contacting support.">
      <span>{org.id}</span><button aria-label="Copy organisation ID" onClick={copy}>{copied?<Check/>:<Copy/>}</button>
    </Detail>
    <Detail label="Your role" hint="Your level of access in this organisation."><span className="capitalize">{org.role}</span></Detail>
    <h2>Preferences</h2>
    <Detail label="Theme" hint="Choose how the console looks in this browser.">
      <DropdownMenu><DropdownMenuTrigger aria-label={'Theme: '+modes[mode]}>{modes[mode]}<ChevronsUpDown/></DropdownMenuTrigger>
        <DropdownMenuContent align="end"><DropdownMenuRadioGroup value={mode} onValueChange={v=>setMode(v as keyof typeof modes)}>
          {Object.entries(modes).map(([id,label])=><DropdownMenuRadioItem key={id} value={id}>{label}</DropdownMenuRadioItem>)}
        </DropdownMenuRadioGroup></DropdownMenuContent>
      </DropdownMenu>
    </Detail>
    {!isMobile&&<Detail label="Expanded sidebar" hint="Show labels alongside the main navigation icons.">
      <Switch aria-label="Expanded sidebar" checked={open} onCheckedChange={setOpen}/>
    </Detail>}
  </PersonalPage>
}
export function SettingsAccount(){
  const me=useMe()
  if(me.isPending)return null
  if(!isExample(me.data))return <AccountPage title="Account" clearDone={()=>{}}>{a=><Part title="Details" desc="Review your account details.">
    <Row title="Name" detail={[a.profile.firstName,a.profile.lastName].join(' ').trim()}><Go href={actionUrl({add:'name'})}>Edit name</Go></Row>
    <Row title="Email" detail={a.profile.email}/>
  </Part>}</AccountPage>
  return <PersonalPage title="Account" description="Review your account details.">
    <h2>Details</h2>
    <EditableName/>
    <Detail label="Email" hint="The email address you use to sign in."><span>{me.data?.email}</span></Detail>
    <Detail label="Plan" hint="The plan for your current organisation."><Link to="/usage" search={{view:'billing'}}>Pro</Link></Detail>
  </PersonalPage>
}
const topics=[
  ['agents','Agent setup','When an agent is ready or needs your attention.'],
  ['backups','Backup failures','When a scheduled backup fails.'],
  ['support','Support replies','When Arc Forge replies to one of your requests.'],
  ['billing','Billing updates','When an invoice is ready or a payment fails.']
] as const
export function SettingsNotifications(){
  const me=useMe()
  if(me.isPending)return null
  if(!isExample(me.data))return <PersonalPage title="Notifications" description="Notification preferences are unavailable for this account.">{null}</PersonalPage>
  return <NotificationPreview/>
}
function NotificationPreview(){
  const me=useMe().data!
  const key='preview-notifications:'+me.accounts![0].id+':'+me.email
  const [enabled,update]=useState<string[]>(()=>{
    try{const stored=JSON.parse(localStorage.getItem(key)??'null');if(Array.isArray(stored))return stored}catch{}
    return ['backups','support','billing']
  })
  function change(id:string,on:boolean){
    const next=on?[...enabled,id]:enabled.filter(item=>item!==id)
    try{localStorage.setItem(key,JSON.stringify(next));update(next)}catch{toast.error('Could not save preferences in this browser.')}
  }
  return <PersonalPage title="Notifications" description="These preview preferences stay in this browser. No emails are sent.">
    <h2>Email notifications</h2>
    <Detail label="Email address" hint="The email linked to your account."><span>{me.email}</span></Detail>
    {topics.map(([id,label,hint])=><Detail key={id} label={label} hint={hint}>
      <Switch aria-label={label} checked={enabled.includes(id)} onCheckedChange={on=>change(id,on)}/>
    </Detail>)}
  </PersonalPage>
}
