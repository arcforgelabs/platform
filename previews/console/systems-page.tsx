import {useSyncExternalStore as useSystemSnapshot} from 'react'
import * as DesktopMenu from '@radix-ui/react-dropdown-menu'
import { DropdownMenuItem as DesktopItem, DropdownMenuRadioItem as DesktopRadio, DropdownMenuSeparator as DesktopDivider, DropdownMenuCheckboxItem as DesktopCheck } from '@/components/ui/dropdown-menu'
import { Ellipsis as DesktopOptions, MousePointer2 as DesktopPointer, Unplug as DesktopDisconnect } from 'lucide-react'
import { Activity as StatsIcon, PanelRightOpen, X as CloseSystem, VolumeX, Maximize2 as EnterScreen, Minimize2 as ExitScreen, Folder as DesktopFolder, Globe as DesktopBrowser, RotateCw, Monitor as SystemMonitor, Cpu as SystemCPU, MemoryStick as SystemMemory, HardDrive as SystemDisk, ListFilter as SystemFilter } from 'lucide-react'
import { useQuery as useInventoryQuery } from '@tanstack/react-query'
import { useMe as useSystemsOwner } from '@/lib/api'

type Machine = {
  id:string; name:string; os:string; host?:string; desktop?:boolean; online?:boolean; agent?:string
  specs?:{cpu:string; ram:number; cpuHistory:number[]; memoryHistory:number[]; volumes:Volume[]; location:string}
}

type Volume = {name:string; used:number; total:number}

// One sample per minute, only for the local example inventory.
function sampleMetrics(cpu:number, memory:number, volumes:Volume[]) {
  const history = (value:number,variation:number) => Array.from({length:31},(_,i)=>{
    const phase=i+value
    const change=Math.sin(phase*.52)+.55*Math.sin(phase*2.2)+(phase%13===0?2.6:0)
    return i===30 ? value : Math.min(100, Math.max(1,value+variation*change))
  })
  return {cpuHistory:history(cpu,5), memoryHistory:history(memory,2), volumes}
}

function exampleSystems():Machine[] {
  let labels:Record<string,string> = {}
  try { labels = JSON.parse(localStorage.getItem('preview-agent-names') || '{}') || {} } catch {}
  const hosts = previewHosts.map(({gatewayId,members,id},i) => ({
    id, name:gatewayId, agent:members.map(a=>labels[a.name] || a.name).join(', '),
    os:'Ubuntu 24.04 LTS', desktop:true,online:true,
    specs:{cpu:'2 vCPU',ram:8,...sampleMetrics([18,7,32,12,26][i],[35,27,56,49,40][i],[
      {name:'/',used:[42,12,30,24,34][i],total:100},
      ...(i===0?[{name:'/srv/openclaw-worktrees',used:11,total:100}]:[])
    ]),location:'Vultr · Sydney'}
  }))
  return [...hosts,
    {id:'studio',name:'Studio Mac',os:'macOS',host:hosts[0].id,desktop:true,online:true,
      specs:{cpu:'8 cores',ram:16, ...sampleMetrics(23,61,[{name:'Macintosh HD',used:241,total:512}]),location:'Apple silicon'}},
    {id:'laptop',name:'Work laptop',os:'Windows 11',host:hosts[0].id,desktop:true,online:true,
      specs:{cpu:'12 cores',ram:32, ...sampleMetrics(9,38,[{name:'C:',used:317,total:512},{name:'D:',used:125,total:512}]),location:'Intel Core i7'}},
    {id:'desktop',name:'Office desktop',os:'Ubuntu 24.04 LTS',host:hosts[2].id,desktop:true,online:true,
      specs:{cpu:'8 cores',ram:32, ...sampleMetrics(31,49,[{name:'/',used:138,total:512},{name:'/data',used:362,total:1024},{name:'/backup',used:92,total:256}]),location:'AMD Ryzen 7'}}]
}

async function systemInventory(account:string,signal:AbortSignal) {
  const base = '/api/accounts/'+encodeURIComponent(account)+'/boxes'
  async function read(path:string) {
    const result = await fetch(path,{signal})
    if (!result.ok) throw Error('Inventory unavailable')
    return result.json()
  }
  const {boxes} = await read(base) as {boxes:{id:string;label:string}[]}
  const groups = await Promise.all(boxes.map(async box => {
    const host:Machine = {id:box.id,name:box.label || box.id,os:''}
    try {
      const {devices} = await read(base+'/'+encodeURIComponent(box.id)+'/devices')
      const computers:Machine[] = devices.map((d:{id:string;name:string;platform:string;connected:boolean;desktop?:boolean}) => ({
        id:box.id+'/'+d.id,name:d.name,os:d.platform,online:d.connected,desktop:d.desktop,host:box.id
      }))
      return {items:[host,...computers],failed:false}
    } catch { return {items:[host],failed:true} }
  }))
  return {items:groups.flatMap(g=>g.items),failed:groups.some(g=>g.failed)}
}

export function SystemsPage() {
  const owner = useSystemsOwner()
  const account = owner.data?.accounts?.[0]?.id
  const preview = account === 'c7k2mq' && owner.data?.email === 'owner@example.test'
  const inventory = useInventoryQuery({
    queryKey:['systems',account,preview], enabled:!!account,
    queryFn:({signal})=>preview ? {items:exampleSystems(),failed:false} : systemInventory(account!,signal),
    refetchInterval:preview ? false : 30000,
  })
  const statuses=useSystemSnapshot(subscribeHealth,()=>previewHosts.map(h=>runtime(h.gatewayId)).join(',')).split(',')
  const inventoryItems=(inventory.data?.items ?? []).map(m=>{
    if(!preview || m.host)return m
    const state=statuses[previewHosts.findIndex(h=>h.id===m.id)]
    return !state||state==='online'?m:{...m,online:false}
  })
  const choices = preview ? previewAgentChoices() : inventoryItems.filter(m=>!m.host).map(m=>({id:m.id,name:m.name,palette:'crimson'}))
  const [linkedId] = useState(()=>new URLSearchParams(location.search).get('system'))
  const linked = inventoryItems.find(m=>m.id===linkedId)
  const scope = useAgentScope(choices,()=>{
    select(null);find('');setStatus('All')
    const url=new URL(location.href)
    url.searchParams.delete('system')
    history.replaceState(history.state,'',url)
  },true,linked?.host ?? linked?.id)
  const hostId=preview ? previewHost(scope.id)?.id : scope.id
  const systems = inventoryItems.filter(m=>!scope.id || (m.host || m.id)===hostId)
  const [sort,sortBy] = useState('Online first')
  const [status,setStatus] = useState('All')
  const [selected,select] = useState(()=>new URLSearchParams(location.search).get('system'))
  const [search,find] = useState('')

  const [compact,collapse] = useState(false)
  const visible = systems.filter(m=>(status==='All' || systemState(m)===status) &&
    [m.name,m.os,m.agent,m.id].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a,b)=>{
      const priority=sort==='Online first'?'Online':'Offline'
      const order=sort==='Alphabetical'?0:Number(systemState(b)===priority)-Number(systemState(a)===priority)
      return order || a.name.localeCompare(b.name,undefined,{numeric:true,sensitivity:'base'})
    })
  const groups = systemGroups.map(label=>({label,items:visible.filter(m=>systemGroup(m)===label)}))
    .filter(group=>group.items.length)
  const active = visible.find(m=>m.id===selected) ?? groups[0]?.items[0]
  useEffect(()=>{if(!selected && active)select(active.id)},[selected,active?.id])
  function pick(id:string) {
    select(id)
    const url = new URL(location.href)
    url.searchParams.set('system',id)
    // Preserve an explicit All agents scope when reloading a device link.
    url.searchParams.set('agent',scope.id)
    history.replaceState(history.state,'',url)
  }
  const message = owner.isError || inventory.isError ? 'Could not load systems.' : owner.isPending || (account && inventory.isPending) ? 'Loading devices…' : systems.length ? 'No devices match your filters.' : 'No devices yet.'
  return <Page fluid title="Systems" contentClassName="oc-customize">
    <div className="oc-workspace sys-workspace" data-compact={compact}>
      <aside aria-label="Systems">
        <header><strong>Systems</strong>{scope.picker}<button className="oc-fold" aria-label="Collapse systems" onClick={()=>collapse(true)}><CatalogPanel /></button></header>
        <div className="sys-search"><Search /><input type="search" placeholder="Find a device…" aria-label="Find a device" value={search} onChange={e=>find(e.target.value)} />
          <Popover><PopoverTrigger asChild><button aria-label="Filter & sort devices" data-filtered={status!=='All'||sort!=='Online first'}><SystemFilter /></button></PopoverTrigger>
          <PopoverContent align="end" sideOffset={0} collisionPadding={8} className="sys-filter">
            <small>Sort by</small>{['Alphabetical','Online first','Offline first'].map(k=><button key={k} aria-pressed={sort===k} onClick={()=>sortBy(k)}>{k}{sort===k && <Check size={15} strokeWidth={1.75}/>}</button>)}
            <hr/><small>Status</small>{['All','Online','Offline'].map(k=><button key={k} aria-pressed={status===k} onClick={()=>setStatus(k)}>{k}{status===k && <Check size={15} strokeWidth={1.75}/>}</button>)}
            </PopoverContent></Popover>
          <button className="sys-refresh" aria-label="Refresh devices" disabled={inventory.isFetching} onClick={()=>inventory.refetch()}><RotateCw/></button>
        </div>
        {active && <select className="sys-mobile" aria-label="Select a device" value={active.id} onChange={e=>pick(e.target.value)}>
          {groups.map(({label,items})=><optgroup key={label} label={label}>
            {items.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}
          </optgroup>)}
        </select>}
        <div className="sys-list" aria-label="Devices">
          {!visible.length && <p role="status">{message}</p>}
          {groups.map(({label,items})=><nav key={label} aria-label={label}>
            <h3>{label}<span>{items.length}</span></h3>
            {items.map(m=>
              <button key={m.id} title={m.name} aria-description={[systemState(m),m.os].filter(Boolean).join(" · ")} aria-pressed={m===active} onClick={()=>pick(m.id)}>
                <i className="sys-dot" data-online={m.online} aria-label={systemState(m)}/>
                <span>{m.name}</span><small title={m.os}>{m.online ? m.os.replace(/ LTS$/, '') : systemState(m)}</small>
                {m.host ? <SystemMonitor aria-label="Paired device"/> : <GatewayIndicator gateway={preview?m.name:undefined}/>}
              </button>)}</nav>)}
        </div>
      </aside>
      <div className="oc-content">
        {compact && <div><button className="sys-expand" onClick={()=>collapse(false)}><CatalogPanel size={15}/> Systems</button></div>}
        {inventory.data?.failed && <p>Some computer lists are unavailable.</p>}
        {active ? <SystemOverview agent={scope.id} machine={active} systems={systems} preview={preview} go={id=>{setStatus('All');find('');pick(id)}}/> : <p>{message}</p>}
      </div>
    </div>
  </Page>
}

const systemGroups=['Gateways','Paired nodes'] as const
function systemGroup(m:Machine) { return m.host ? 'Paired nodes' : 'Gateways' }

function systemState(m:Machine) { return m.online===undefined?'Unknown':m.online?'Online':'Offline' }

function GatewayIndicator({gateway}:{gateway?:string}) {
  const {health,label,Icon}=usePreviewConnector(gateway)
  return health==='online'?<Server aria-label="Gateway"/>:<Icon className="connector-alert" aria-label={'Gateway · '+label}/>
}

function RuntimePreview({id,name}:{id:string;name:string}){
  const {agentState,setRuntime}=usePreviewConnector(undefined,id)
  return <div className="af-runtime">
    <span>{name}</span>
    <div>{(['online','updating','offline'] as const).map(state=><button key={state}
      aria-label={name+' '+state} aria-pressed={agentState===state} onClick={()=>setRuntime(id,state)}>{state}</button>)}</div>
  </div>
}

function ConnectorDetails({gateway,agent}:{gateway:string;agent:string}) {
  const {health,simulate,label}=usePreviewConnector(gateway,agent)
  const host=previewHosts.find(h=>h.gatewayId===gateway)!
  const target=host.members.find(a=>a.id===agent) ?? host.members[0]
  if(['network','offline','updating'].includes(health))return <div className="sys-connector"><strong>{label}</strong><p>Configuration paused until reconnection.</p></div>
  if(health==='online')return <details className="sys-connector-preview">
    <summary>Arc Forge · Connected</summary>
    <p>Preview a connection issue</p>
    <div><button onClick={()=>simulate('missing')}>Plugin missing</button>
      <button onClick={()=>simulate('disabled')}>Disabled</button>
      <button onClick={()=>simulate('stale')}>No response</button></div>
  </details>
  return <div className="sys-connector">
    <ConnectorHelp key={target.id+health} agent={target.id}/>
    <button className="mt-2 text-xs text-muted-foreground" onClick={()=>simulate('online')}>Simulate restored connection</button>
  </div>
}

function SystemOverview({machine:m,systems,preview,go,agent}:{agent:string;machine:Machine;systems:Machine[];preview:boolean;go:(id:string)=>void}) {
  const linked = systems.filter(x=>m.host ? x.id===m.host : x.host===m.id)
  const gateway=preview && !m.host ? m.name : undefined
  const {health,label,Icon,machine}=usePreviewConnector(gateway,gateway?agent:undefined)
  const host=gateway?previewHosts.find(h=>h.gatewayId===gateway):undefined
  const spec = m.specs
  const [details,toggleDetails]=useState(()=>new URLSearchParams(location.search).get('details')==='1')
  const [stats,toggleStats]=useState(true)
  const standalone = new URLSearchParams(location.search).get('desktop')==='1'
  const closeButton=useRef<HTMLButtonElement>(null)
  const trigger=useRef<HTMLButtonElement>(null)
  useEffect(()=>{if(details)closeButton.current?.focus()},[details])
  function closeDetails(){toggleDetails(false);trigger.current?.focus()}
  const desktop=<SystemDesktop key={m.id} machine={m} preview={preview} standalone={standalone}/>
  if(standalone) return <div className="remote-window">{desktop}</div>
  return <section className="sys-view">
    <header className="oc-heading"><div><h2>{m.name}</h2><p><i className="sys-dot" data-online={machine==='online' && m.online}/>{[m.host?'Paired node':'Gateway',m.os,machine!=='online'||m.online===true?null:systemState(m)].filter(Boolean).join(' · ')}{health!=='online' && <button className="connector-alert" onClick={()=>{toggleDetails(true);closeButton.current?.focus()}} aria-controls="system-details"><Icon size={14}/>{label}</button>}</p></div>
      <div className="sys-actions">
        {preview && <small>Sample data</small>}
        {spec && <button aria-label={stats?'Hide statistics':'Show statistics'} title={stats?'Hide statistics':'Show statistics'} aria-pressed={stats} onClick={()=>toggleStats(!stats)}><StatsIcon/></button>}
        <button ref={trigger} title="Device details" aria-label="Device details" aria-controls="system-details" aria-expanded={details} onClick={()=>toggleDetails(!details)}><PanelRightOpen/></button>
      </div></header>
    {spec && stats && <div className="sys-metrics" inert={machine!=='online'} key={m.id}>
      <ResourceHistory label="CPU" samples={spec.cpuHistory} capacity={spec.cpu} />
      <ResourceHistory label="Memory" samples={spec.memoryHistory} capacity={spec.ram} />
      <div className="sys-volumes">
        <small><SystemDisk size={16}/>Storage used</small>
        {spec.volumes.map(volume=><div key={volume.name}>
          <div><span title={volume.name}>{volume.name}</span><span>{volume.used} / {volume.total} GB</span></div>
          <meter min={0} max={volume.total} value={volume.used} aria-label={volume.name+' storage used in GB'}/>
        </div>)}
      </div>
    </div>}
    <div className="sys-stage">
      {desktop}
      {details && <section id="system-details" aria-label="Device details" onKeyDown={e=>{if(e.key==='Escape')closeDetails()}}>
      <header><strong>Device details</strong><button ref={closeButton} aria-label="Close details" onClick={closeDetails}><CloseSystem/></button></header>
      {gateway && health!=='online' && <ConnectorDetails key={gateway} gateway={gateway} agent={agent}/>}
      {host && <details className="sys-connector-preview">
        <summary>Preview connection states</summary>
        <RuntimePreview id={host.gatewayId} name="Gateway"/>
        {host.members.map(a=><RuntimePreview key={a.id} id={a.id} name={a.name}/>)}
      </details>}
      <h3>{m.name}</h3>
    <dl>{[['Status',machine==='online'?systemState(m):machine==='offline'?'Offline':'Updating'],['Type',m.host?'Paired node':'Gateway'],[m.host?'Processor':'Hosting',spec?.location],['Platform',m.os],['Agents',m.agent],['Backups',m.agent?'Daily · Entire computer':undefined]].map(([key,value])=>value && <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
    {gateway && health==='online' && <ConnectorDetails key={gateway} gateway={gateway} agent={agent}/>}
    {spec && <>{m.agent&&<p className="my-3 text-xs text-muted-foreground">Last backup today at 02:00 UTC. Restoring this computer affects all its agents.</p>}<h3>Reported statistics</h3>
    <dl><div><dt>CPU</dt><dd>{spec.cpu}</dd></div><div><dt>Memory</dt><dd>{spec.ram} GB</dd></div>
      {spec.volumes.map(v=><div key={v.name}><dt>{v.name}</dt><dd>{v.used} / {v.total} GB</dd></div>)}</dl></>}
    <h3>{m.host?'Connected through':'Paired nodes'}</h3>
    <div className="sys-links">{linked.map(x=><button key={x.id} onClick={()=>{closeDetails();go(x.id)}}>
      {x.host?<SystemMonitor/>:<Server/>}<span>{x.name}<small>{x.os}</small></span>
      <small><i className="sys-dot" data-online={x.online}/>{systemState(x)}</small><ChevronRight/>
    </button>)}{!linked.length && <p>No paired nodes.</p>}</div>
      </section>}
    </div>
  </section>
}

function ResourceHistory({label,samples,capacity}:{label:'CPU'|'Memory';samples:number[];capacity:string|number}) {
  const [cursor,inspect]=useState<number|null>(null)
  const gradient=useId()
  const last=samples.length-1
  const index=cursor ?? last
  const x=(i:number)=>i/last*300
  const y=(pct:number)=>55-pct*.52
  const points=samples.map((v,i)=>x(i)+','+y(v)).join(' ')
  const Icon=label==='CPU'?SystemCPU:SystemMemory
  const value=typeof capacity==='number' ? (capacity*samples[index]/100).toFixed(1)+' GB' : Math.round(samples[index])+'%'
  return <div className="sys-history">
    <small><Icon size={16}/>{label}<span>{cursor===null?'Last 30 min':index===last?'Now':(last-index)+' min ago'}</span></small>
    <strong>{value}</strong><span>{typeof capacity==='number'?'/ '+capacity+' GB':capacity}</span>
    <svg viewBox="0 0 300 58" preserveAspectRatio="none" role="img" aria-label={label+' over the last 30 minutes, '+value}
      onPointerMove={e=>{
        const rect=e.currentTarget.getBoundingClientRect()
        inspect(Math.max(0,Math.min(last,Math.round((e.clientX-rect.left)/rect.width*last))))
      }} onPointerLeave={()=>inspect(null)}>
      <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="currentColor" stopOpacity=".38"/><stop offset="1" stopColor="currentColor" stopOpacity=".02"/>
      </linearGradient></defs>
      <polygon fill={'url(#'+gradient+')'} points={'0,58 '+points+' 300,58'}/>
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="1.7" vectorEffect="non-scaling-stroke" strokeLinejoin="round"/>
      {cursor!==null && <line x1={x(index)} x2={x(index)} y1="0" y2="58" stroke="currentColor" opacity=".5"/>}
      <circle cx={Math.max(3,Math.min(297,x(index)))} cy={y(samples[index])} r="2.6" fill="currentColor"/>
    </svg>
  </div>
}

import * as DesktopSharing from '@radix-ui/react-popover'

function SharedDesktopAgents({members,container}:{members:ReturnType<typeof previewAgentChoices>;container?:HTMLElement|null}){
  const portrait=(a:typeof members[number])=><img key={a.id} alt="" src={'/lobsterdex/'+readPalette(a.id,a.palette)+'.svg'}/>
  return <DesktopSharing.Root>
    <DesktopSharing.Trigger className="remote-sharing" aria-label={'Shared desktop and browser · '+members.map(a=>a.name).join(', ')}>
      <span className="remote-faces">{members.slice(0,3).map(portrait)}</span>
      <span>{members.length} agents</span><PickerArrow/>
    </DesktopSharing.Trigger>
    <DesktopSharing.Portal container={container}>
      <DesktopSharing.Content align="start" sideOffset={8} collisionPadding={8} aria-label="Shared desktop and browser" className="remote-members">
        <strong>Shared desktop and browser</strong>
        <ul>{members.map(a=><li key={a.id}>{portrait(a)}<span>{a.name}</span></li>)}</ul>
      </DesktopSharing.Content>
    </DesktopSharing.Portal>
  </DesktopSharing.Root>
}

function SystemDesktop({machine,preview,standalone}:{machine:Machine;preview:boolean;standalone:boolean}) {
  const computer=preview?previewHosts.find(h=>h.id===(machine.host||machine.id)):undefined
  const {machine:gatewayState,health:desktopHealth}=usePreviewConnector(computer?.gatewayId)
  const panel=useRef<HTMLDivElement>(null)
  const [controlling,control]=useState(false)
  const [actual,setActual]=useState(false)
  const [fullscreen,setFullscreen]=useState(false)
  const [connected,connect]=useState(true)
  const [floating,float]=useState(false)
  const [error,setError]=useState('')
  useEffect(()=>{
    if(gatewayState!=='online'||desktopHealth==='network'){control(false);float(false);connect(false)}
  },[gatewayState,desktopHealth])
  const photo=machine.id==='studio'?'water':machine.id==='laptop'?'mountain':machine.id==='desktop'?'pines':'forest'
  const url=new URL('/systems',location.origin)
  url.searchParams.set('system',machine.id)
  url.searchParams.set('desktop','1')
  useEffect(()=>{
    function sync(){setFullscreen(!!panel.current && document.fullscreenElement===panel.current)}
    document.addEventListener('fullscreenchange',sync)
    return ()=>document.removeEventListener('fullscreenchange',sync)
  },[])
  async function expand(){
    try {
      if(fullscreen) await document.exitFullscreen()
      else await panel.current?.requestFullscreen()
    } catch {setError('Fullscreen unavailable. Open the desktop in a new window.')}
  }
  if(gatewayState!=='online'||desktopHealth==='network')return <div className="remote-empty"><SystemMonitor/>{gatewayState==='updating'?'Gateway updating':'Connection unavailable'}</div>
  if(!preview || !machine.desktop || !machine.online) return <div className="remote-empty"><SystemMonitor/>{machine.online===false?'This device is offline':'No desktop available'}</div>
  const host=previewHosts.find(h=>h.id===machine.id)
  const members=host && host.members.length>1 ? previewAgentChoices().filter(a=>host.members.some(m=>m.id===a.id)) : []
  const screen=<div className="remote-screen">
    <img src={'/'+photo+'.jpg'} alt={machine.name+' desktop preview'} draggable={false}/>
    <div className="remote-dock" aria-hidden><DesktopBrowser/><DesktopFolder/><Terminal/></div>
  </div>
  if(!connected) return <div className="remote-empty"><SystemMonitor/>Desktop disconnected<button onClick={()=>connect(true)}>Reconnect</button></div>
  return <div ref={panel} className="remote-panel">
    <div className="remote-toolbar">
      {members.length>1 && <SharedDesktopAgents members={members} container={fullscreen?panel.current:undefined}/>}
      {controlling && <small className="remote-notice" role="status">Preview only · No input sent</small>}
      <button className="remote-control" title="Control preview · No input is sent to this device." aria-pressed={controlling} onClick={()=>control(!controlling)}><DesktopPointer/>{controlling?'Release control':'Take control'}</button>
      <button aria-label={fullscreen?'Exit fullscreen':'Enter fullscreen'} title={fullscreen?'Exit fullscreen':'Enter fullscreen'} onClick={expand}>{fullscreen?<ExitScreen/>:<EnterScreen/>}</button>
      <DesktopMenu.Root modal={false}>
        <DesktopMenu.Trigger aria-label="Desktop options" title="Desktop options"><DesktopOptions/></DesktopMenu.Trigger>
        <DesktopMenu.Portal container={fullscreen?panel.current:undefined}>
          <DesktopMenu.Content className="remote-options" align="end" sideOffset={6} collisionPadding={8}>
            <DesktopMenu.Label>Desktop size</DesktopMenu.Label>
            <DesktopMenu.RadioGroup value={actual?'actual':'fit'} onValueChange={v=>setActual(v==='actual')}>
              <DesktopRadio value="fit">Fit to window</DesktopRadio>
              <DesktopRadio value="actual">Actual size</DesktopRadio>
            </DesktopMenu.RadioGroup>
            <DesktopDivider/>
            <DesktopCheck checked={floating} onCheckedChange={float}>Picture in picture</DesktopCheck>
            {!standalone && <DesktopItem asChild>
              <a href={url.href} target="_blank" rel="noopener noreferrer"><ExternalLink/>Open in new tab</a>
            </DesktopItem>}
            <DesktopItem disabled><VolumeX/>Audio unavailable</DesktopItem>
            <DesktopDivider/>
            <DesktopItem onSelect={()=>{control(false);float(false);connect(false)}}><DesktopDisconnect/>Disconnect</DesktopItem>
          </DesktopMenu.Content>
        </DesktopMenu.Portal>
      </DesktopMenu.Root>
    </div>
    {error && <small role="status">{error}</small>}
    <div className="remote-canvas" data-actual={actual}>{screen}</div>
    {floating && <div className="remote-mini">{screen}<button aria-label="Close picture in picture" onClick={()=>float(false)}><CloseSystem/></button></div>}
  </div>
}
