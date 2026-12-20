import { useSyncExternalStore, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Unplug, RadioTower, Network, Check, Clock3, ChevronRight, Pencil, Ellipsis, DatabaseBackup, Smile, Grid2x2Plus, LifeBuoy, Maximize2, Archive, Trash2 } from 'lucide-react'
import { Dialog, DialogContent, DialogTitle, DialogHeader, DialogDescription, DialogTrigger } from '@/components/ui/dialog'
import { AgentKind, AgentStatus, CopyAgentUrl } from 'arc-card-metadata'
import { OpenClawMark } from '@/components/openclaw-mark'
import { Button } from "@/components/ui/button"
import { DropdownMenuSeparator, DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem } from '@/components/ui/dropdown-menu'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import palettes from '../../../vendor/openclaw-lobsterdex/shell-colors.json'

const choices = Object.keys(palettes).filter(key => !['ascii', 'pixel'].includes(key))

// One pattern and clock per grid. Only the visible rain needs to animate.
const rainStarts = new WeakMap<Element, number>()
const rain = Array.from({ length: 32 }, (_, i) => {
  const height = [4, 16, 27].includes(i) ? 104 : 35 + (i * 43 + 17) % 66
  return <i key={i} style={{
    left: (i + .5) / 32 * 100 + '%',
    '--rise': -height + '%',
    '--delay': ((i * 37) % 97) * 13 + 'ms',
    '--duration': Math.round(height * 1.18 * (12 + ((i * 7 + 1) % 13))) + 'ms',
    '--steps': Math.round(height / 4),
    '--trail': 20 + (i * 17 % 31) + 'px',
    '--brightness': .32 + (i * 13 % 40) / 100,
  } as React.CSSProperties} />
})

function portraitStyle(key: string) {
  const motion: Record<string, string> = {
    balloon: 'balloon-float 2s alternate', ghost: 'balloon-float 2s alternate',
    cryptid: 'cryptid-sway 2.5s alternate', rubberduck: 'duck-bob 1.6s',
    plush: 'breathe 2s', selene: 'breathe 2s',
  }
  return {
    '--dex-shell': key === 'mood' ? '#7f77dd' : palettes[key as keyof typeof palettes],
    '--dex-motion': 'lobster-pet-' + (motion[key] ?? 'waddle 1.15s'),
  } as React.CSSProperties
}

export function readPalette(id: string, fallback: string) {
  try { const palette = localStorage.getItem('lobsterdex:' + id) || fallback
    return choices.includes(palette) ? palette : 'crimson'
  } catch { return choices.includes(fallback) ? fallback : 'crimson' }
}

export function LobsterPortrait({ id, fallback = 'crimson' }: { id: string; fallback?: string }) {
  const palette = usePalette(id, fallback)
  const portrait = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const stage = portrait.current!
    const card = stage.closest('.dex-card, [data-slot="card"]') ?? stage
    const grid = card.closest('.preview-build-list') ?? card.parentElement ?? card
    function syncRain() {
      const now = Number(document.timeline.currentTime ?? performance.now())
      const start = rainStarts.get(grid) ?? now
      rainStarts.set(grid, start)
      stage.style.setProperty('--rain-elapsed', (now - start) + 'ms')
    }
    card.addEventListener('pointerenter', syncRain)
    stage.addEventListener('focusin', syncRain)
    return () => {
      card.removeEventListener('pointerenter', syncRain)
      stage.removeEventListener('focusin', syncRain)
    }
  }, [])
  return <div className="dex-stage" ref={portrait} style={portraitStyle(palette)}
    onPointerMove={event => {
      if (event.pointerType === "touch") return
      const stage = event.currentTarget
      const bounds = stage.getBoundingClientRect()
      const x = (event.clientX - bounds.left) / bounds.width
      stage.style.setProperty("--dex-shift", (x - .5) * 24 + "px")
    }} onPointerLeave={event => event.currentTarget.style.removeProperty("--dex-shift")}>
    <div className="dex-rain" aria-hidden>{rain}</div>
    <span className="dex-portrait"><img src={'/lobsterdex/' + palette + '.svg'} alt="" /></span>
  </div>
}

function usePalette(id: string, fallback: string) {
  return useQuery({
    queryKey: ['lobsterdex', id], queryFn: () => readPalette(id, fallback),
    initialData: () => readPalette(id, fallback), staleTime: Infinity,
  }).data
}

export function AvatarPicker({ id, fallback = 'crimson', open, onOpenChange: setOpen, onCloseAutoFocus }: {
  id: string; fallback?: string; open: boolean; onOpenChange: (v: boolean) => void; onCloseAutoFocus?: (e: Event) => void
}) {
  const palette = usePalette(id, fallback)
  const client = useQueryClient()
  return (
    <Dialog open={open} onOpenChange={setOpen}><DialogContent onCloseAutoFocus={onCloseAutoFocus}><DialogHeader><DialogTitle>Choose a Lobsterdex avatar</DialogTitle>
    <DialogDescription>Saved in this browser.</DialogDescription></DialogHeader>
    <div className='dex-picker'>{choices.map(key => <button style={portraitStyle(key)} type='button' key={key} aria-pressed={palette === key} onClick={() => {
      try { localStorage.setItem('lobsterdex:' + id, key) } catch {}
      client.setQueryData(['lobsterdex', id], key); setOpen(false)
    }}><img alt='' src={'/lobsterdex/' + key + '.svg'} />{key}</button>)}</div></DialogContent></Dialog>
  )

}

const sampleInventory = [
  { agentId:'barnacle', gatewayId:'barnacle-gw', name: 'Barnacle', palette: 'crimson' },
  { agentId:'puddle', gatewayId:'barnacle-gw', name: 'Puddle', palette: 'rubberduck' },
  { agentId:'zephyr', gatewayId:'zephyr-gw', name: 'Zephyr', palette: 'balloon' },
  { agentId:'scout', gatewayId:'scout-gw', name: 'Scout', palette: 'cryptid' },
  { agentId:'luna', gatewayId:'luna-gw', name: 'Luna', palette: 'selene' },
]

// Stable console IDs keep existing bookmarks and per-agent preferences intact.
export const examples = sampleInventory.map(a=>({...a,id:'example-'+a.agentId}))
export const previewHosts = [...new Set(examples.map(a=>a.gatewayId))].map(gatewayId=>{
  const members=examples.filter(a=>a.gatewayId===gatewayId)
  return {gatewayId, members, id:'example-'+gatewayId.slice(0,-3)}
})
type ConnectorState = 'online'|'missing'|'stale'|'disabled'
type RuntimeState = 'online'|'offline'|'updating'
type Health = 'unknown' | ConnectorState | RuntimeState | 'network'
const sampleHealth:Record<string,ConnectorState>={'zephyr-gw':'missing','scout-gw':'stale'}
const healthEvent='preview-connector-change'
const connectionLabels:Record<Health,string>={
  missing:'Arc Forge plugin missing',disabled:'Arc Forge plugin disabled',stale:'Arc Forge not responding',
  unknown:'Status unavailable',offline:'Offline',updating:'Updating',online:'Connected',network:'Network offline'
}
export function subscribeHealth(refresh:()=>void) {
  const events=['storage',healthEvent,'online','offline']
  events.forEach(event=>window.addEventListener(event,refresh))
  return ()=>events.forEach(event=>window.removeEventListener(event,refresh))
}
function readSignal(key:string,fallback='online'){
  return localStorage.getItem(key) ?? fallback
}
export function runtime(id?:string):RuntimeState {
  const value=id && readSignal('preview-runtime:'+id)
  return value==='offline'||value==='updating'?value:'online'
}
function connector(id?:string):ConnectorState {
  if(!id)return 'online'
  const signal=readSignal('preview-connector:'+id,sampleHealth[id])
  if(signal==='disabled'||signal==='missing'||signal==='online')return signal
  return Number(signal)>Date.now()-90000?'online':'stale'
}
function signal(key:string,status:RuntimeState|ConnectorState) {
  if(localStorage.getItem(key)===status)return
  localStorage.setItem(key,status)
  localStorage.setItem(key+':changed',String(Date.now()))
  window.dispatchEvent(new Event(healthEvent))
}
export function reportedHealth(claw?:import('@/lib/api').Claw): Health {
  if(!claw)return 'online'
  const check=claw.checks?.at(-1)?.state
  if(claw.status==='updating')return 'updating'
  if(claw.status==='offline'||check==='down')return 'offline'
  if(check==='unknown')return 'unknown'
  return claw.status==='online'||check==='ok'?'online':'unknown'
}
export function usePreviewConnector(gatewayId?:string,agentId?:string,reported:Health='online') {
  function checkConnection():Health {
    if(!navigator.onLine)return 'network'
    if(reported!=='online')return reported
    if(runtime(gatewayId)!=='online')return runtime(gatewayId)
    if(runtime(agentId)!=='online')return runtime(agentId)
    return connector(gatewayId)
  }
  const health=useSyncExternalStore(subscribeHealth,checkConnection)
  const machine=useSyncExternalStore(subscribeHealth,()=>runtime(gatewayId))
  const agentState=useSyncExternalStore(subscribeHealth,()=>runtime(agentId))
  const plugin=useSyncExternalStore(subscribeHealth,()=>connector(gatewayId))
  const subject=machine!=='online'?'Gateway':agentState!=='online'?'Agent':''
  const label=subject && health!=='network'?subject+' '+connectionLabels[health].toLowerCase():connectionLabels[health]
  function simulate(status:ConnectorState) {
    if(gatewayId)signal('preview-connector:'+gatewayId,status)
  }
  function setRuntime(id:string,status:RuntimeState){
    signal('preview-runtime:'+id,status)
  }
  return {health,label,simulate,checkConnection,machine,agentState,plugin,setRuntime,
    Icon:health==='updating'?Clock3:health==='stale'?RadioTower:Unplug}
}

// Derived issues never own edit permissions. Dismissing one only hides that occurrence.
export function connectionIssues(preview:boolean,claws:import('@/lib/api').Claw[]=[]) {
  const items:{id:string;state:Health;name:string;label:string;href:string;stamp:string}[]=[]
  function add(id:string,state:Health,name:string,href:string){
    if(state==='online')return
    items.push({id,state,name,label:connectionLabels[state],href,stamp:readSignal(id+':changed','0')})
  }
  if(!navigator.onLine)add('network','network','Console','')
  for(const claw of claws){
    if(claw.archive && claw.archive!=='available')continue
    add('reported:'+claw.name,reportedHealth(claw),claw.label||claw.name,'/customize?agent='+encodeURIComponent(claw.name))
  }
  let names:Record<string,string>={}
  if(preview)try{names=JSON.parse(localStorage.getItem('preview-agent-names')||'{}')??{}}catch{}
  if(preview)for(const host of previewHosts){
    const href=previewSystemUrl(host.id,host)
    add('preview-runtime:'+host.gatewayId,runtime(host.gatewayId),host.gatewayId,href)
    add('preview-connector:'+host.gatewayId,connector(host.gatewayId),host.gatewayId,href)
    for(const agent of host.members)add('preview-runtime:'+agent.id,runtime(agent.id),names[agent.name]||agent.name,previewSystemUrl(agent.id,host))
  }
  return items.sort((a,b)=>Number(b.stamp)-Number(a.stamp))
}
export function previewSystemUrl(id:string,host:typeof previewHosts[number]) {
  return '/systems?'+new URLSearchParams({system:host.id,agent:id,details:'1'})
}
export function SharedComputerLink({id,name}:{id:string;name:string}) {
  const host=previewHost(id)
  if(!host || host.members.length<2)return null
  const system=previewSystemUrl(id,host)
  return <Tooltip delayDuration={1000}><TooltipTrigger asChild>
    <a className="dex-host" href={system} aria-label={'Shared computer for '+name}>
      <span className="dex-host-faces">{host.members.filter(a=>a.id!==id).slice(0,3).map(a=><img key={a.id} src={'/lobsterdex/'+readPalette(a.id,a.palette)+'.svg'} alt=""/>)}</span><Network size={15}/>
    </a>
  </TooltipTrigger><TooltipContent>Shared computer</TooltipContent></Tooltip>
}

export function previewHost(id:string) {
  return previewHosts.find(h=>h.members.some(a=>a.id===id))
}

export function rememberAgent(id: string) {
  try { localStorage.setItem('last-opened-agent', id) } catch {}
}

export function recentAgentId() {
  try { return localStorage.getItem('last-opened-agent') } catch { return null }
}

export function HomePortrait({ id, palette = 'crimson' }: { id?: string; palette?: string }) {
  if (!id) return <HomeLobster />
  return <img src={'/lobsterdex/' + readPalette(id, palette) + '.svg'} alt="" width={108} height={108} />
}

export function PreviewAgents({ search, builds }: { search: string; builds: AgentBuild[] }) {
  const query = search.trim().toLowerCase()
  const [names, setNames] = useState<Record<string, string>>(() => {
    try { return JSON.parse(localStorage.getItem('preview-agent-names') || '{}') } catch { return {} }
  })
  function rename(key: string, name: string) {
    const updated = { ...names, [key]: name }
    setNames(updated)
    try { localStorage.setItem('preview-agent-names', JSON.stringify(updated));window.dispatchEvent(new Event(healthEvent)) } catch {}
  }
  const visible = examples.filter(e => ((names[e.name] || e.name) + ' ' + e.palette + ' ' + e.gatewayId + ' deployed example').toLowerCase().includes(query))
  return (
    <div className="preview-build-list">
      {visible.map(example => <DeployedExample key={example.name} example={example} name={names[example.name] || example.name} onRename={value => rename(example.name, value)} />)}
      {builds.filter(b => b.name.toLowerCase().includes(query)).map(b => <AgentBuildCard key={b.id} build={b} />)}
    </div>
  )
}

function DeployedExample({ example, name, onRename }: {
  example: typeof examples[number]; name: string; onRename: (value: string) => void
}) {
  const {id,gatewayId,agentId}=example
  const host=previewHost(id)!
  const system=previewSystemUrl(id,host)
  const {health,label,Icon,machine,agentState}=usePreviewConnector(gatewayId,id)
  const target=new URL('/new','https://'+gatewayId+'.example')
  target.searchParams.set('agent',agentId)
  const url = new URL('/agents', window.location.origin)
  url.searchParams.set('previewAgent', id)
  const menu = useRef<HTMLButtonElement>(null)
  const [avatarOpen, setAvatarOpen] = useState(false)
  const [dialog, setDialog] = useState(() => new URLSearchParams(location.search).get('previewAgent') === id ? 'open' : '')
  useEffect(() => {
    if (dialog === 'open') rememberAgent(id)
  }, [dialog, id])
  const disconnected=health!=='online'
  useEffect(()=>{
    if(disconnected){
      setAvatarOpen(false)
      setDialog(current=>current==='rename'?'':current)
    }
  },[disconnected])
  const [draft, setDraft] = useState(name)
  function close() {
    setDialog('')
    if (new URLSearchParams(location.search).get('previewAgent') === id) {
      const current = new URL(location.href)
      current.searchParams.delete('previewAgent')
      history.replaceState(history.state, '', current)
    }
  }
  return <article className="dex-card" aria-label={name + ' deployed example'}>
    <div className="dex-art">
      <LobsterPortrait id={id} fallback={example.palette} />
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <Button ref={menu} variant="outline" size="icon" className="dex-more rounded-full" type="button" aria-label={'More for ' + name}><Ellipsis /></Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" onCloseAutoFocus={e => e.preventDefault()}>
          <DropdownMenuItem disabled={disconnected} onSelect={() => { setDraft(name); setDialog('rename') }}><Pencil />Rename</DropdownMenuItem>
          <DropdownMenuItem disabled={disconnected} onSelect={() => setAvatarOpen(true)}><Smile />Avatar</DropdownMenuItem>
          {/* Local examples have no support account or provisioned box. */}
          <DropdownMenuItem disabled><LifeBuoy />Support</DropdownMenuItem>
          <DropdownMenuItem disabled><Maximize2 />Resize</DropdownMenuItem>
          <DropdownMenuItem disabled><Archive />Archive</DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" disabled><Trash2 />Delete</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
    <AvatarPicker id={id} fallback={example.palette} open={avatarOpen} onOpenChange={setAvatarOpen}
      onCloseAutoFocus={event => { event.preventDefault(); menu.current?.focus() }} />
    <div className="dex-body">
      <div className="dex-heading">
        <button type="button" className="dex-open" aria-label={'Open ' + name + ' in OpenClaw preview'} onClick={() => setDialog('open')}>
          <OpenClawMark outline /><span>Open</span>
        </button>
        <strong>{name}</strong>
        <SharedComputerLink id={id} name={name}/>
      </div>
      <div className="dex-meta">
        {machine==='online'&&agentState==='online'?<AgentStatus state="ok" label="Online" />:<span className="af-unavailable" title={label}>{label}</span>}
        <AgentKind />
        <CopyAgentUrl url={url.href} label={name} />
        <Tooltip><TooltipTrigger asChild><a className="dex-customize" aria-label={'Backups on '+gatewayId} href={system}><DatabaseBackup size={16}/></a></TooltipTrigger><TooltipContent>Computer backups · {gatewayId}</TooltipContent></Tooltip>
        <Tooltip delayDuration={350}><TooltipTrigger asChild>
          <a className="dex-customize" href={'/customize?agent=' + id} aria-label={'Customize ' + name}><Grid2x2Plus size={16} /></a>
        </TooltipTrigger><TooltipContent>Customize</TooltipContent></Tooltip>
        {health!=='online' && <Tooltip delayDuration={350}><TooltipTrigger asChild>
          <a className="dex-customize connector-alert" href={system} aria-label={name+' · '+label+' · Device details'}><Icon size={16}/></a>
        </TooltipTrigger><TooltipContent>{label} · Device details</TooltipContent></Tooltip>}
      </div>
    </div>
    <Dialog open={!!dialog} onOpenChange={open => { if (!open) close() }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{dialog === 'rename' ? 'Rename agent' : name}</DialogTitle>
          <DialogDescription>{dialog === 'rename' ? 'Saved in this browser.' : 'OpenClaw preview · This example has no live gateway.'}</DialogDescription>
        </DialogHeader>
        {dialog === 'rename' ? <form className="dex-rename" onSubmit={e => {
          e.preventDefault()
          if (!disconnected && draft.trim()) { onRename(draft.trim()); close() }
        }}>
          <input autoFocus aria-label="Agent name" maxLength={60} value={draft} onChange={e => setDraft(e.target.value)} />
          <button disabled={!draft.trim()}>Save</button>
        </form> : <div className="space-y-3 text-sm">
          <p>New chat with {name}</p>
          <code className="block rounded-lg bg-muted p-3">{target.host}{target.pathname}{target.search}</code>
          <a className="underline" href={'/customize?agent='+id}>Customize {name}</a>
        </div>}
      </DialogContent>
    </Dialog>
  </article>
}

export function AgentBuildCard({ build }: { build: AgentBuild }) {
  const buildPalette = useMemo(() => readPalette(build.id, 'blue'), [build.id])
  return <article className="dex-card" aria-label={build.name + ' build'}>
    <div className="dex-art" data-building="true">
      <span className="dex-portrait" aria-hidden="true">
        <img src={'/lobsterdex/' + buildPalette + '.svg'} alt="" />
        <i />
      </span>
    </div>
    <div className="dex-body">
      <div className="dex-heading">
        <span className="dex-pending-mark" aria-hidden="true"><OpenClawMark outline /></span>
        <strong>{build.name}</strong>
      </div>
      <div className="dex-meta">
        <span className="dex-pending"><Clock3 size={16} />Setting up</span>
        <Dialog>
          <DialogTrigger asChild>
            <button type="button" className="dex-details" aria-label={'Build details for ' + build.name}>
              Details <ChevronRight size={14} />
            </button>
          </DialogTrigger>
          <DialogContent className="dex-progress">
            <DialogHeader>
              <DialogTitle>{build.name}</DialogTitle>
              <DialogDescription><BuildStatus build={build} /></DialogDescription>
            </DialogHeader>
            <ol className="dex-steps">{build.steps.map((step, i) => (
              <li key={step} data-complete={i < build.completed} aria-current={i === build.completed ? 'step' : undefined}>
                <span>{i < build.completed ? <Check size={15} strokeWidth={2.5} aria-label="Complete" /> : i + 1}</span>
                {step}
              </li>
            ))}</ol>
            <BuildActivity build={build} />
          </DialogContent>
        </Dialog>
      </div>
    </div>
  </article>
}

export type AgentBuild = {
  id: string; name: string; startedAt: number; template: string; hosting: string
  icon: string | null; completed: number; steps: string[]; status: string; preview: boolean
}

export function useAgentBuilds() {
  return useQuery({
    queryKey: ['preview-agent-builds'],
    queryFn: async ({ signal }) => {
      const response = await fetch('/api/preview/template-orders', { signal })
      if (!response.ok) throw Error('Could not load builds.')
      return (await response.json()).builds as AgentBuild[]
    },
    refetchInterval: 15000,
  })
}

function BuildStatus({ build }: { build: AgentBuild }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const seconds = Math.max(0, Math.floor((now - build.startedAt) / 1000))
  const elapsed = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0')
  return <span className="tabular-nums">Step {Math.min(build.completed + 1, build.steps.length)} of {build.steps.length} · <Clock3 size={13} className="inline" /> <time>{elapsed}</time></span>
}


function BuildActivity({ build }: { build: AgentBuild }) {
  const client = useQueryClient()
  const [expanded, setExpanded] = useState(false)
  const [entries, setEntries] = useState<string[]>([])
  const [notice, setNotice] = useState('')
  useEffect(() => {
    if (!expanded) return
    const stream = new EventSource('/api/preview/template-orders?activity=' + encodeURIComponent(build.id))
    stream.onmessage = event => {
      const update = JSON.parse(event.data)
      setEntries(update.entries)
      setNotice('')
      client.setQueryData<AgentBuild[]>(['preview-agent-builds'], rows =>
        rows?.map(row => row.id === build.id ? update.build : row))
    }
    stream.onerror = () => setNotice(stream.readyState === EventSource.CLOSED ? 'Live updates unavailable' : 'Reconnecting…')
    stream.addEventListener('missing', () => {
      stream.close()
      setNotice('Activity unavailable')
    })
    return () => stream.close()
  }, [expanded, build.id, client])
  return <details className="dex-activity" onToggle={e => setExpanded(e.currentTarget.open)}>
    <summary><ChevronRight size={16} />Build activity</summary>
    <div role="log" aria-label="Setup updates">
      {!entries.length && <p>{build.status}</p>}
      {entries.map((entry, index) => <p key={index}>{entry}</p>)}
      {notice && <p>{notice}</p>}
    </div>
    <small>{build.preview && 'Preview · '}{build.hosting} · {build.template} · Arc Forge tools</small>
  </details>
}
