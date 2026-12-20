import * as CatalogDialog from '@radix-ui/react-dialog'
import { X as CatalogClose } from 'lucide-react'
import { examples as previewAgents, readPalette, previewHosts, previewHost, reportedHealth, runtime, subscribeHealth, usePreviewConnector, SharedComputerLink, previewSystemUrl } from "arc-preview-build-card"
import { PanelLeft as CatalogPanel, ChevronDown as PickerArrow, Bot as AllAgentsIcon } from "lucide-react"

import {Switch as AgentSwitch} from '@/components/ui/switch'
import {DropdownMenu as AgentMenu, DropdownMenuTrigger as AgentTrigger, DropdownMenuContent as AgentContent, DropdownMenuRadioGroup as AgentOptions, DropdownMenuRadioItem as AgentOption} from '@/components/ui/dropdown-menu'

const customizeSections = [
  ['plugin','Plugins',Plug], ['skill','Skills',Sparkles],
  ['workshop','Skill workshop',WandSparkles], ['templates','Templates',OpenClawMark],
  ['agent','Agent settings',Settings2],
] as const

import { useClaws as useCustomizeAgents } from '@/lib/api'
import { Popover, PopoverTrigger, PopoverContent } from '@/components/ui/popover'
import { Command, CommandInput, CommandItem, CommandEmpty, CommandList } from '@/components/ui/command'

type CustomizeAgent = { id:string; name:string; palette:string }
type CustomizeSection = typeof customizeSections[number][0]

export function previewAgentChoices():CustomizeAgent[] {
  let labels:Record<string,string> = {}
  try { labels = JSON.parse(localStorage.getItem('preview-agent-names') || '{}') ?? {} } catch {}
  return previewAgents.map(({name,palette,id})=>({name:labels[name] || name,palette,id}))
}

export function useAgentScope(agents:CustomizeAgent[], reset:()=>void, allowAll=true, linkedAgent?:string) {
  const owner = useSystemsOwner().data
  const key = owner?.accounts?.[0]?.id ? 'console-agent:' + owner.accounts[0].id : null
  const [choice,setChoice] = useState<string|null>(null)
  const [direct] = useState(()=>new URLSearchParams(location.search).get('agent'))
  const all = {id:'',name:'All agents',palette:''}
  let saved:string|null = null
  try { if (key) saved = localStorage.getItem(key) } catch {}
  const requested = choice ?? direct ?? linkedAgent ?? saved
  const selected = agents.find(a=>a.id===requested) ?? (allowAll && agents.length>1 ? all : agents[0])
  function remember(id:string) {
    try { if (key) localStorage.setItem(key,id) } catch {}
  }
  useEffect(()=>{
    if (selected && selected.id===requested && (choice!==null || direct || linkedAgent)) remember(selected.id)
  },[key,selected?.id,requested,choice,direct,linkedAgent])
  function pick(id:string) {
    remember(id)
    setChoice(id)
    reset()
    const url = new URL(location.href)
    if (id) url.searchParams.set('agent',id)
    else url.searchParams.delete('agent')
    history.replaceState(history.state,'',url)
  }
  const options = allowAll && agents.length>1 ? [all,...agents] : agents
  return {id:selected?.id || '', picker:selected ? <AgentPicker agents={options} selected={selected} pick={pick}/> : null}
}

function AgentPicker({agents, selected, pick}: {agents:CustomizeAgent[]; selected:CustomizeAgent; pick:(id:string)=>void}) {
  const [open,setOpen] = useState(false)
  const avatar = (a:CustomizeAgent) => a.id ? <img className="oc-agent-face" src={'/lobsterdex/' + readPalette(a.id,a.palette) + '.svg'} alt="" /> : <AllAgentsIcon className="oc-all-agents" />
  if (agents.length === 1) return <span role="img" aria-label={selected.name} title={selected.name}>{avatar(selected)}</span>
  return <Popover open={open} onOpenChange={setOpen}>
    <PopoverTrigger asChild><button className="oc-agent-trigger" aria-label={'Agent: ' + selected.name} title={selected.name}>
      {avatar(selected)}<PickerArrow />
    </button></PopoverTrigger>
    <PopoverContent className="oc-agent-menu" align="end">
      <Command><CommandInput placeholder="Search agents" /><CommandList>
        <CommandEmpty>No matching agents</CommandEmpty>
        {agents.map(a => <CommandItem key={a.id} value={a.name + ' ' + a.id} onSelect={() => {setOpen(false);pick(a.id)}}>
          {avatar(a)}<span>{a.name}</span>{a.id === selected.id && <Check aria-label="Selected" />}
        </CommandItem>)}
      </CommandList></Command>
    </PopoverContent>
  </Popover>
}

export function CustomizePage() {
  const query = useCustomizeAgents()

  const [section,setSection] = useState<CustomizeSection>(() =>
    customizeSections.find(([id]) => id === new URLSearchParams(location.search).get('section'))?.[0] ?? 'plugin')
  useEffect(() => {
    const url = new URL(location.href)
    if (section === 'plugin') url.searchParams.delete('section')
    else url.searchParams.set('section',section)
    history.replaceState(history.state, '', url)
  }, [section])
  const [settings,setSettings] = useState(false)
  const agents = query.data?.length ? query.data.filter(a => !a.archive || a.archive === 'available').map(a => ({
    name:a.label || a.name, id:a.name, palette:a.appearance?.palette ?? 'crimson',
  })) : previewAgentChoices()
  const scope = useAgentScope(query.data ? agents : [],()=>setSettings(false),false)
  const selected = agents.find(a=>a.id===scope.id)
  return <Page fluid title="Customize" contentClassName="oc-customize">
    {query.isPending ? 'Loading agents…' : query.isError ? 'Could not load agents.' : !selected ? 'No active agents.' :
      <CustomizeWorkspace key={selected.id} agent={selected.id} identity={selected} reported={reportedHealth(query.data?.find(a=>a.name===selected.id))} section={section} setSection={setSection}
        settings={settings} setSettings={setSettings} selector={scope.picker} />}
  </Page>
}

const sampleGatewayPlugins:Record<string,string[]> = {
  'barnacle-gw':['anthropic','openai','google','document-extract','deep-research'],
  'zephyr-gw':['canvas','elevenlabs','runway','talk-voice','google'],
  'scout-gw':['github','github-copilot','ollama','openrouter','anthropic'],
  'luna-gw':['azure-speech','microsoft','openai','skill-workshop'],
}
const connectorId='arcforgelabs-connector'

function ConnectorHelp({agent}:{agent:string}) {
  const host=previewHost(agent)!
  const {health,label,checkConnection}=usePreviewConnector(host.gatewayId)
  const [copy,setCopy]=useState<'ready'|'copied'|'manual'>('ready')
  const [checked,setChecked]=useState(false)
  const name=previewAgentChoices().find(a=>a.id===agent)!.name
  const action={
    unknown:'check status',offline:'check connectivity',updating:'check update status',network:'check connectivity',
    online:'check for an approved update',
    disabled:'reactivate the plugin',
    missing:'reinstall the plugin',
    stale:'diagnose the connection',
  }[health]
  const prompt=[
    'Please help me '+action+' for Arc Forge on '+host.gatewayId+' (agent '+host.members.find(a=>a.id===agent)!.agentId+').',
    'Verify the gateway and inspect the Arc Forge plugin (arcforgelabs-connector, @arcforgelabs/openclaw-connector). Check installation, version, enabled state and connection first.',
    'Explain what you found. Ask for confirmation before changes or a restart.'+(host.members.length>1?' This gateway is shared.':''),
    'Use only a verified compatible Arc Forge release. Preserve settings and never expose credentials. If permissions, pairing or the approved package are unavailable, stop and tell me what an administrator needs to do.',
    'After any approved repair, verify the plugin loads and tell me how to confirm sync in Arc Forge.'
  ].join(' ')
  async function copyPrompt(){
    try {await navigator.clipboard.writeText(prompt);setCopy('copied')}
    catch {setCopy('manual')}
  }
  return <div className="connector-help">
    <strong>{health==='online'?'Update Arc Forge':label}</strong>
    <p>{health==='online'?'Updates require gateway access. ': 'Arc Forge can’t reach '+host.gatewayId+' through the plugin. '}Ask {name} to {action} with this prompt.</p>
    <div className="connector-actions">
      <button type="button" onClick={copyPrompt}>{copy==='copied'?<Check size={14}/>:<Copy size={14}/>}{copy==='copied'?'Copied':'Copy prompt'}</button>
      <a href={'/agents?previewAgent='+encodeURIComponent(agent)} target="_blank" rel="noopener noreferrer">Open {name}<ExternalLink size={13}/></a>
      {health!=='online' && <button type="button" onClick={()=>setChecked(checkConnection()===health)}>Check again</button>}
    </div>
    {copy==='manual' && <textarea aria-label="Recovery prompt" readOnly rows={5} onFocus={e=>e.currentTarget.select()} value={prompt}/>}
    <small role="status">{checked?'Still disconnected. ':''}{copy==='manual'?'Select and copy the prompt above. ':''}Preview only · No live gateway</small>
  </div>
}

function IndividualSettings({identity,enabled,offline,warning,gateway}:{
  identity:CustomizeAgent;enabled:Set<string>;offline:boolean;warning:React.ReactNode;gateway:React.ReactNode
}) {
  const key='preview-agent-settings:'+identity.id
  const [prefs,setPrefs]=useState<{model?:string;blocked?:string[]}>(()=>{
    try{return JSON.parse(localStorage.getItem(key)||'{}') ?? {}}catch{return {}}
  })
  function save(next:typeof prefs){
    if(offline)return
    localStorage.setItem(key,JSON.stringify(next))
    setPrefs(next)
  }
  const models=['Gateway default',...[
    ['anthropic','Claude Sonnet 4.5'],['openai','GPT-5 mini'],['google','Gemini 2.5 Flash'],
  ].filter(([id])=>enabled.has(id)).map(([,model])=>model)]
  const model=prefs.model && models.includes(prefs.model)?prefs.model:models[0]
  const blocked=prefs.blocked ?? []
  const tools=[
    ['browser','Browser','Browse websites and interact with pages.'],
    ['parallel','Web search','Search the web using Parallel.'],
    ['knowledge','Knowledge','Use saved knowledge in responses.'],
    ['document-extract','Document extraction','Read text from uploaded documents.'],
    ['github','GitHub','Use the connected GitHub tools.'],
  ]
  return <section className="oc-settings">
    <header className="oc-heading"><div><h2>Agent settings</h2>
      <p>Changes apply only to {identity.name} in this preview.</p></div>{gateway}</header>
    {warning}
    <div className="oc-settings-controls agent-preferences" inert={offline}>
      <div><img alt="" className="oc-agent-face" src={'/lobsterdex/'+readPalette(identity.id,identity.palette)+'.svg'}/><strong>{identity.name}</strong></div>
      <div><span>Primary model</span>
        <AgentMenu key={String(offline)}><AgentTrigger className="agent-model" aria-label={'Primary model · '+model}>{model}<PickerArrow size={14}/></AgentTrigger>
          <AgentContent align="end"><AgentOptions value={model} onValueChange={model=>save({...prefs,model})}>
            {models.map(m=><AgentOption key={m} value={m}>{m}</AgentOption>)}
          </AgentOptions></AgentContent>
        </AgentMenu>
      </div>
      <h3>Tool access</h3>
      {tools.filter(([id])=>enabled.has(id)).map(([id,label,description])=><div key={id}>
        <span>{label}<small>{description}</small></span>
        <AgentSwitch aria-label={label} checked={!blocked.includes(id)}
          onCheckedChange={on=>save({...prefs,blocked:on?blocked.filter(x=>x!==id):[...blocked,id]})}/>
      </div>)}
      <p>Turning off a tool here keeps its plugin installed on the computer.</p>
    </div>
  </section>
}

function CustomizeWorkspace({agent, identity, reported, selector,section,setSection,settings,setSettings}: {
  agent:string; reported:ReturnType<typeof reportedHealth>; identity:CustomizeAgent; selector:React.ReactNode; section:CustomizeSection; setSection:(v:CustomizeSection)=>void
  settings:boolean; setSettings:(v:boolean)=>void
}) {
  const [collapsed, setCollapsed] = useState(false)
  const [peeking, setPeeking] = useState(false)
  const hideTimer = useRef<number | undefined>(undefined)
  function holdSidebar() { window.clearTimeout(hideTimer.current) }
  function hidePreview() {
    holdSidebar()
    hideTimer.current = window.setTimeout(() => setPeeking(false), 180)
  }
  function pinSidebar() {
    holdSidebar()
    setPeeking(false)
    setCollapsed(false)
  }
  useEffect(() => {
    function peek() {
      holdSidebar()
      if (collapsed) setPeeking(true)
    }
    window.addEventListener('customize-peek', peek)
    window.addEventListener('customize-leave', hidePreview)
    window.addEventListener('customize-open', pinSidebar)
    return () => {
      holdSidebar()
      window.removeEventListener('customize-peek', peek)
      window.removeEventListener('customize-leave', hidePreview)
      window.removeEventListener('customize-open', pinSidebar)
    }
  }, [collapsed])
  const [advanced, setAdvanced] = useState(false)
  const [search, setSearch] = useState('')
  const [detail, setDetail] = useState('')
  const host=previewHost(agent)
  const shared=host && host.members.length>1
  const key = 'preview-customize:' + agent
  const pluginKey='preview-plugins:'+host?.gatewayId
  const [values, setValues] = useState<ProfileCustomization>(() => {
    try {
      const saved=JSON.parse(localStorage.getItem(key) || 'null') ?? emptyCustomization
      if(!host)return saved
      const plugins=JSON.parse(localStorage.getItem(pluginKey) || 'null') ?? Array.from(new Map(host.members.flatMap(a=>{
        const tools=JSON.parse(localStorage.getItem('preview-customize:'+a.id)||'null')?.tools??[]
        return tools.filter(t=>t.kind==='plugin').map(t=>[t.ref,t])
      })).values())
      return {...saved,tools:[...saved.tools.filter(t=>t.kind!=='plugin'),...plugins]}
    } catch { return emptyCustomization }
  })
  function customize(next:ProfileCustomization) {
    if(readOnly.current || checkConnection()!=='online')return
    setValues(next)
    if(host)localStorage.setItem(pluginKey,JSON.stringify(next.tools.filter(t=>t.kind==='plugin')))
    localStorage.setItem(key, JSON.stringify(host?{...next,tools:next.tools.filter(t=>t.kind!=='plugin')}:next))
  }
  const {health,label,Icon,plugin,checkConnection,simulate:setSignal}=usePreviewConnector(host?.gatewayId,agent,reported)
  const [confirmRemove,setConfirmRemove]=useState(false)
  useEffect(()=>{setConfirmRemove(false);if(health!=='online')setDetail('')},[health])
  function simulate(status:'disabled'|'missing'|'stale') {
    setSignal(status)
    setConfirmRemove(false)
    setDetail('')
  }
  const offline=health!=='online'
  const readOnly=useRef(offline)
  readOnly.current=offline
  const gateway=host && <div className="oc-gateway">
    <a href={previewSystemUrl(agent,host)}><Server size={15}/>{host.gatewayId}</a>
    <SharedComputerLink id={agent} name={previewAgentChoices().find(a=>a.id===agent)!.name}/>
  </div>
  const unavailable=['unknown','updating','offline','network'].includes(health)
  const warning=offline && <details className="oc-connection" key={health}>
    <summary>
      {unavailable?<Icon size={18}/>:<img src="/plugin-icons/arcforgelabs-connector.png" alt="Arc Forge" width={22} height={22}/>}
      <strong>{unavailable?label:health==='missing'?'Plugin missing':health==='disabled'?'Plugin disabled':'Not responding'}</strong>
      <span>{unavailable?'Details':'How to fix'}</span><PickerArrow size={15}/>
    </summary>
    <ConnectorHelp agent={agent}/>
    <a className="text-xs" href={previewSystemUrl(agent,host)}>Device details</a>
  </details>
  const inventory=host && ['browser','device-pair','file-transfer',...(sampleGatewayPlugins[host.gatewayId] ?? [])]
  const bundled = plannedBoxPlugins.filter(p => (!inventory || p.source==='Managed box' || inventory.includes(p.id))
    && !(host && p.id===connectorId && plugin==='missing')).map(p => ({
    id:p.id,
    label:p.label, icon:p.icon, description:p.description, ref:p.ref || p.id, kind:'plugin', tool:undefined,
  }))
  const bundledRefs=new Set(bundled.map(p => p.ref === 'lossless-claw' ? '@martian-engineering/lossless-claw' : p.ref))
  const installed = [...values.tools.filter(t=>t.kind!=='plugin'||!bundledRefs.has(t.ref)).map(tool => ({
    id:tool.ref,
    label:tool.label, icon:tool.icon, description:tool.summary, ref:tool.ref, kind:tool.kind, tool,
  })), ...bundled]
  function pluginStatus(id:string) {
    if (id===connectorId && plugin==='disabled')return 'Disabled'
    if (host && ['file-transfer','canvas','ollama'].includes(id))return 'Disabled'
    if (host && ['deep-research','elevenlabs','github-copilot','azure-speech'].includes(id))return 'Needs setup'
    return 'Enabled'
  }
  const selected = installed.find(p => p.ref === detail)
  function icon(item: typeof installed[number]) {
    return item.icon ? <img src={item.icon} alt="" loading="lazy" /> : item.kind === 'skill' ? <Sparkles /> : <OpenClawMark />
  }
  const [settingsKind,setSettingsKind]=useState('plugin')
  const opener=useRef<HTMLElement|null>(null)
  function showSettings(ref = '',kind:string=section) {
    opener.current=document.activeElement as HTMLElement
    setSettingsKind(kind)
    setConfirmRemove(false);setDetail(ref); setAdvanced(false); setSearch(''); setSettings(true)
  }
  function remove(tool:ProfileDependency) {
    customize({...values, tools:values.tools.filter(t => t !== tool)})
    setDetail('')
  }
  return <div className="oc-workspace" data-compact={collapsed} data-peek={peeking}>
    <aside id="customize-sidebar" onPointerEnter={holdSidebar} onPointerLeave={hidePreview}>
      <header><strong>Customize</strong>{selector}<button className="oc-fold" aria-label={collapsed ? 'Pin Customize sidebar' : 'Collapse Customize sidebar'} title={collapsed ? 'Pin sidebar' : 'Collapse sidebar'}
        onClick={() => { if (collapsed) pinSidebar(); else setCollapsed(true) }}><CatalogPanel size={15}/></button></header>
      <nav aria-label="Customize">
        {customizeSections.map(([id,label,Icon]) => <button key={id} title={label} aria-label={label} aria-pressed={section === id} onClick={() => {
          setSettings(false)
          setSection(id)
        }}><Icon /><span>{label}</span></button>)}
      </nav>
      <h3>Installed</h3>
      <div className="oc-installed-list" inert={offline}>
        {installed.map(item => <button key={item.kind+item.ref} title={item.label} onClick={() => {
          showSettings(item.ref,item.kind)
        }}>{icon(item)}<span>{item.label}</span></button>)}
      </div>
    </aside>
    <div className="oc-content" key={section}>
      {section==='agent' ? <IndividualSettings identity={identity} gateway={gateway} offline={offline} warning={warning}
        enabled={new Set(installed.filter(item=>item.kind==='plugin' && pluginStatus(item.id)==='Enabled').map(item=>item.id))}/> :
      section === 'templates' ? <OpenClawSetupMock embedded scenario={null} /> :
      section === 'workshop' ? <SkillWorkshop agent={agent} offline={offline} warning={warning} /> :
      <ProfileToolBrowser view={section} creator={{values:{customize:values},customize}}
        workspace={{gateway,warning,offline,sharedGateway:shared?host.gatewayId:undefined,settings:() => showSettings(),bundled:bundledRefs}} />}
    </div>
    <CatalogDialog.Root open={settings} onOpenChange={setSettings}>
      <CatalogDialog.Portal>
        <CatalogDialog.Overlay className="catalog-shade"/>
        <CatalogDialog.Content className="catalog-sheet oc-settings"
          onOpenAutoFocus={e=>{e.preventDefault();(e.currentTarget as HTMLElement).querySelector<HTMLButtonElement>('button[data-dismiss]')?.focus()}}
          onCloseAutoFocus={e=>{e.preventDefault();opener.current?.focus({preventScroll:true})}}>
          <header className="oc-heading">
            <div><CatalogDialog.Title>{settingsKind==='plugin'?'Plugins':'Skills'}</CatalogDialog.Title>
              <CatalogDialog.Description>Manage {settingsKind} settings and access.</CatalogDialog.Description>
            </div>
            {settingsKind==='plugin' && gateway}
            <CatalogDialog.Close data-dismiss aria-label="Close settings"><CatalogClose size={18}/></CatalogDialog.Close>
          </header>
          <div className="catalog-sheet-body">
        {warning}
        <div className="oc-settings-controls" inert={offline}>
        <div className="oc-setting-tabs" role="group" aria-label="Settings views">{['Installed','Advanced'].map((label,i) =>
          <button key={label} aria-pressed={advanced === !!i} onClick={() => {setAdvanced(!!i);setDetail('')}}>{label}</button>)}</div>
        {advanced ? <label className="profile-sandbox-option">Allow all tools in the sandbox
          <input type="checkbox" disabled={offline} checked={values.sandboxAll} onChange={e => customize({...values,sandboxAll:e.target.checked})} /></label>
        : selected ? <div className="oc-detail">
          <button onClick={() => setDetail('')}><ArrowLeft size={15}/> Installed</button>
          <h3>{selected.label}</h3><p>{selected.description}</p>
          {host && selected.id===connectorId ? offline ? null : confirmRemove ? <>
            <p>Uninstall Arc Forge from {host.gatewayId}? Console sync will stop for {host.members.map(a=>a.name).join(' and ')}. Other plugins will stay installed.</p>
            <div className="flex gap-2"><Button variant="outline" onClick={()=>setConfirmRemove(false)}>Cancel</Button>
              <Button variant="destructive" onClick={()=>simulate('missing')}>Confirm uninstall</Button></div>
          </> : <>
            <small className="oc-installed">Connected · Simulated heartbeat</small>
            <ConnectorHelp agent={agent}/>
            <div className="flex flex-wrap gap-2"><Button variant="outline" onClick={()=>simulate('disabled')}>Simulate disabled</Button>
              <Button variant="outline" onClick={()=>simulate('stale')}>Simulate missed heartbeat</Button>
              <Button variant="outline" onClick={()=>setConfirmRemove(true)}>Uninstall</Button></div>
          </> : selected.tool ? <Button disabled={offline} variant="outline" onClick={() => remove(selected.tool!)}>Remove</Button> : <small>Included with this computer</small>}
        </div> : <>
          <label className="template-browser-search"><Search/><input type="search" placeholder={settingsKind==="plugin"?"Search installed plugins":"Search installed skills"} value={search} onChange={e => setSearch(e.target.value)} /></label>
          <div className="oc-settings-list">{installed.filter(item => item.kind === settingsKind && item.label.toLowerCase().includes(search.toLowerCase())).map(item =>
            <button key={item.ref} onClick={() => setDetail(item.ref)}>{icon(item)}<span>{item.label}<small>{item.description}</small></span>
              {settingsKind==='plugin' && <em data-status={pluginStatus(item.id)}>{pluginStatus(item.id)}</em>}<ChevronRight /></button>)}</div>
        </>}
        </div>
          </div>
        </CatalogDialog.Content>
      </CatalogDialog.Portal>
    </CatalogDialog.Root>
  </div>
}
const learningModes = [
  ['Off','Learning off','The agent does not save or update skills on its own.'],
  ['Propose','Learning from work, asks before saving','Review proposed changes before they become learned skills.'],
  ['Auto','Learning from work, saves on its own','The agent saves and improves skills as it works.'],
] as const

function SkillWorkshop({agent,offline,warning}:{agent:string;offline:boolean;warning:React.ReactNode}) {
  const key = 'preview-customize:' + agent + ':workshop'
  const sample = agent === 'example-puddle'
  const [data,save] = useState(() => {
    const initial = {enabled:agent !== 'example-scout',mode:sample ? 1 : 0,draft:sample ? 'pending' : 'none'}
    try {return {...initial,...JSON.parse(localStorage.getItem(key) || '{}')}} catch {return initial}
  })
  function update(patch:Partial<typeof data>) {
    if(offline)return
    const next = {...data,...patch}
    save(next)
    localStorage.setItem(key,JSON.stringify(next))
  }
  const [tab,setTab] = useState('Learned skills')
  const [historyOpen,setHistoryOpen] = useState(false)
  useEffect(()=>{if(offline){setMenu(false);setHistoryOpen(false)}},[offline])
  const mode = learningModes[data.mode] ?? learningModes[0]
  const pending = data.draft === 'pending'
  const accepted = data.draft === 'applied'
  const [menu,setMenu] = useState(false)
  return <section className="sw-library oc-workshop">
    <header className="oc-heading"><div><h2>Skill workshop</h2>
      <p>Drafts, recent changes, and skills your agent learned. <a href="https://docs.openclaw.ai/tools/skill-workshop" target="_blank" rel="noreferrer">Learn more</a></p>
    </div>
    {data.enabled && <div className="sw-learning" inert={offline}>
      <span className="sw-learning__state"><i className={'sw-learning__dot' + (data.mode ? ' sw-learning__dot--auto' : '')}/>{mode[1]}</span>
      <Popover open={!offline && menu} onOpenChange={setMenu}>
        <PopoverTrigger asChild><button title="Skill Workshop learning mode" aria-label="Skill Workshop learning mode"><Settings size={16}/></button></PopoverTrigger>
        <PopoverContent align="end" className="sw-learning-menu oc-popover">
          <div className="sw-learning-menu__mode"><span className="sw-learning-menu__label">Learning</span>
            <div className="settings-segmented">{learningModes.map(([name],i) =>
              <button key={name} className="settings-segmented__btn" aria-pressed={data.mode===i} onClick={() => update({mode:i})}>{name}</button>)}</div>
            <p className="sw-learning-menu__hint">{mode[2]}</p>
          </div>
          <button className="sw-learning-menu__learn" onClick={() => {setMenu(false);setHistoryOpen(true)}}>
            <span><strong>Learn from history</strong><span>Open a session to look for lessons in past conversations.</span></span><WandSparkles />
          </button>
          <small>Preview only · Saved in this browser</small>
        </PopoverContent>
      </Popover>
    </div>}
    </header>
    {warning}
    <div className="oc-workshop-controls" inert={offline}>
    {!data.enabled ? <div className="sw-empty">
      <strong>Skill Workshop is off</strong>
      <Button onClick={() => update({enabled:true})}>Turn on Skill Workshop</Button>
    </div> : !sample ? <div className="sw-empty">
      <span className="sw-empty__icon"><WandSparkles /></span>
      <p>{agent.startsWith('example-') ? 'No learned skills yet. Your agent saves skills here as it learns from its work.' : 'Workshop history is unavailable in this preview.'}</p>
    </div> : <>
      <div className="profile-catalog-chips">{['Drafts','History','Learned skills'].map(label =>
        <button key={label} aria-pressed={tab===label} onClick={()=>setTab(label)}>{label}</button>)}
        <small>Example activity</small>
      </div>
      {tab === 'Drafts' ? pending ? <div className="oc-detail">
        <strong>Weekly handoff · New skill</strong><p>Group unresolved tasks by owner and flag missing due dates.</p>
        <div className="profile-catalog-chips"><Button onClick={()=>update({draft:'applied'})}>Apply</Button>
        <Button variant="outline" onClick={()=>update({draft:'discarded'})}>Discard</Button></div>
      </div> : <p>No drafts yet.</p> : tab === 'History' ? <div className="oc-detail">
        {sample && !pending && <p>Weekly handoff · Draft {data.draft}</p>}
        <p>Release checklist · Updated to include a rollback owner</p>
        <p>Release checklist · Created after a release review</p>
      </div> : <div className="oc-detail">
        <details><summary>Release checklist · 3 uses</summary><p>Learned after a release review. Confirm the test results, release owner and rollback owner before preparing the announcement.</p></details>
        {accepted && <details><summary>Weekly handoff · Not used yet</summary><p>Group unresolved tasks by owner and flag missing due dates.</p></details>}
      </div>}
    </>}
    </div>
    <Dialog open={!offline && historyOpen} onOpenChange={setHistoryOpen}><DialogContent><DialogHeader>
      <DialogTitle>Learn from history</DialogTitle>
      <DialogDescription>OpenClaw starts a chat to review past conversations. This local preview has no connected session history.</DialogDescription>
    </DialogHeader></DialogContent></Dialog>
  </section>
}
