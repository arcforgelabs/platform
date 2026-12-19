import { examples as previewAgents, readPalette, previewHosts, previewHost } from "arc-preview-build-card"
import { PanelLeft as CatalogPanel, ChevronDown as PickerArrow, Bot as AllAgentsIcon } from "lucide-react"

const customizeSections = [
  ['plugin','Plugins',Plug], ['skill','Skills',Sparkles],
  ['workshop','Skill workshop',WandSparkles], ['templates','Templates',OpenClawMark],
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
      <CustomizeWorkspace key={selected.id} agent={selected.id} section={section} setSection={setSection}
        settings={settings} setSettings={setSettings} selector={scope.picker} />}
  </Page>
}

function CustomizeWorkspace({agent, selector,section,setSection,settings,setSettings}: {
  agent:string; selector:React.ReactNode; section:CustomizeSection; setSection:(v:CustomizeSection)=>void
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
      if(!shared)return saved
      const plugins=JSON.parse(localStorage.getItem(pluginKey) || 'null') ?? Array.from(new Map(host.members.flatMap(a=>{
        const tools=JSON.parse(localStorage.getItem('preview-customize:'+a.id)||'null')?.tools??[]
        return tools.filter(t=>t.kind==='plugin').map(t=>[t.ref,t])
      })).values())
      return {...saved,tools:[...saved.tools.filter(t=>t.kind!=='plugin'),...plugins]}
    } catch { return emptyCustomization }
  })
  function customize(next:ProfileCustomization) {
    setValues(next)
    if(shared)localStorage.setItem(pluginKey,JSON.stringify(next.tools.filter(t=>t.kind==='plugin')))
    localStorage.setItem(key, JSON.stringify(shared?{...next,tools:next.tools.filter(t=>t.kind!=='plugin')}:next))
  }
  const bundled = plannedBoxPlugins.map(p => ({
    label:p.label, icon:p.icon, description:p.description, ref:p.ref || p.id, kind:'plugin', tool:undefined,
  }))
  const installed = [...values.tools.map(tool => ({
    label:tool.label, icon:tool.icon, description:tool.summary, ref:tool.ref, kind:tool.kind, tool,
  })), ...bundled]
  const selected = installed.find(p => p.ref === detail)
  function icon(item: typeof installed[number]) {
    return item.icon ? <img src={item.icon} alt="" loading="lazy" /> : item.kind === 'skill' ? <Sparkles /> : <OpenClawMark />
  }
  function showSettings(ref = '') {
    setDetail(ref); setAdvanced(false); setSearch(''); setSettings(true)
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
          setSettings(false);setSection(id)
        }}><Icon /><span>{label}</span></button>)}
      </nav>
      <h3>Installed</h3>
      <div className="oc-installed-list">
        {installed.map(item => <button key={item.kind+item.ref} title={item.label} onClick={() => {
          setSection(item.kind === 'skill' ? 'skill' : 'plugin');showSettings(item.ref)
        }}>{icon(item)}<span>{item.label}</span></button>)}
      </div>
    </aside>
    <div className="oc-content" key={section + String(settings)}>
      {shared&&settings&&section==="plugin"&&<p className="mb-3 text-xs text-muted-foreground">Plugin changes apply to all agents on {host.gatewayId}.</p>}
      {settings ? <section className="oc-settings">
        <button onClick={() => setSettings(false)}><ArrowLeft size={15}/> {section === 'plugin' ? 'Plugins' : 'Skills'}</button>
        <h2>{section === 'plugin' ? 'Plugin' : 'Skill'} settings</h2>
        <p>Changes are saved in this browser for this example agent.</p>
        <div className="profile-catalog-chips">{['Installed','Advanced'].map((label,i) =>
          <button key={label} aria-pressed={advanced === !!i} onClick={() => {setAdvanced(!!i);setDetail('')}}>{label}</button>)}</div>
        {advanced ? <label className="profile-sandbox-option">Allow all tools in the sandbox
          <input type="checkbox" checked={values.sandboxAll} onChange={e => customize({...values,sandboxAll:e.target.checked})} /></label>
        : selected ? <div className="oc-detail">
          <button onClick={() => setDetail('')}><ArrowLeft size={15}/> Installed</button>
          <h3>{selected.label}</h3><p>{selected.description}</p>
          {selected.tool ? <Button variant="outline" onClick={() => remove(selected.tool!)}>Remove</Button> : <small>Included with this preview agent</small>}
        </div> : <>
          <label className="template-browser-search"><Search/><input type="search" placeholder="Search installed" value={search} onChange={e => setSearch(e.target.value)} /></label>
          <div className="oc-settings-list">{installed.filter(item => item.kind === section && item.label.toLowerCase().includes(search.toLowerCase())).map(item =>
            <button key={item.ref} onClick={() => setDetail(item.ref)}>{icon(item)}<span>{item.label}<small>{item.description}</small></span><ChevronRight /></button>)}</div>
        </>}
      </section> : section === 'templates' ? <OpenClawSetupMock embedded scenario={null} /> :
      section === 'workshop' ? <SkillWorkshop agent={agent} /> :
      <ProfileToolBrowser view={section} creator={{values:{customize:values},customize}}
        workspace={{sharedGateway:shared?host.gatewayId:undefined,settings:() => showSettings(),bundled:new Set(bundled.map(p => p.ref === 'lossless-claw' ? '@martian-engineering/lossless-claw' : p.ref))}} />}
    </div>
  </div>
}
const learningModes = [
  ['Off','Learning off','The agent does not save or update skills on its own.'],
  ['Propose','Learning from work, asks before saving','Review proposed changes before they become learned skills.'],
  ['Auto','Learning from work, saves on its own','The agent saves and improves skills as it works.'],
] as const

function SkillWorkshop({agent}:{agent:string}) {
  const key = 'preview-customize:' + agent + ':workshop'
  const sample = agent === 'example-puddle'
  const [data,save] = useState(() => {
    const initial = {enabled:agent !== 'example-scout',mode:sample ? 1 : 0,draft:sample ? 'pending' : 'none'}
    try {return {...initial,...JSON.parse(localStorage.getItem(key) || '{}')}} catch {return initial}
  })
  function update(patch:Partial<typeof data>) {
    const next = {...data,...patch}
    save(next)
    localStorage.setItem(key,JSON.stringify(next))
  }
  const [tab,setTab] = useState('Learned skills')
  const [historyOpen,setHistoryOpen] = useState(false)
  const mode = learningModes[data.mode] ?? learningModes[0]
  const pending = data.draft === 'pending'
  const accepted = data.draft === 'applied'
  const [menu,setMenu] = useState(false)
  return <section className="sw-library oc-workshop">
    <header className="oc-heading"><div><h2>Skill workshop</h2>
      <p>Drafts, recent changes, and skills your agent learned. <a href="https://docs.openclaw.ai/tools/skill-workshop" target="_blank" rel="noreferrer">Learn more</a></p>
    </div>
    {data.enabled && <div className="sw-learning">
      <span className="sw-learning__state"><i className={'sw-learning__dot' + (data.mode ? ' sw-learning__dot--auto' : '')}/>{mode[1]}</span>
      <Popover open={menu} onOpenChange={setMenu}>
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
    <Dialog open={historyOpen} onOpenChange={setHistoryOpen}><DialogContent><DialogHeader>
      <DialogTitle>Learn from history</DialogTitle>
      <DialogDescription>OpenClaw starts a chat to review past conversations. This local preview has no connected session history.</DialogDescription>
    </DialogHeader></DialogContent></Dialog>
  </section>
}
