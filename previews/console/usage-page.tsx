import { demo, useMe } from '@/lib/api'
import { openBillingPortal, useUsage } from '@/lib/console-api'
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip } from 'recharts'
import { useEffect, useState, useRef } from 'react'
import { Dialog, DialogContent, DialogTitle, DialogDescription } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuCheckboxItem } from '@/components/ui/dropdown-menu'
import { UsageView as OriginalUsage } from '@/features/usage'
import { toast } from 'sonner'
import { createFileRoute } from '@tanstack/react-router'
import { Activity, Clock, ChevronLeft, ChevronRight, CalendarDays, CreditCard, ChevronDown, Ellipsis, ListFilter, ArrowDown, ArrowUp, LayoutDashboard, PanelLeft, Wallet, Download } from 'lucide-react'
import { previewAgentChoices, useAgentScope } from '@/features/onboarding/agent-setup'
import { Page } from '@/components/page'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

function UsageSelect({label,options,value,onChange}:{label:string;options:string[];value:string;onChange:(s:string)=>void}){
  return <Select value={value} onValueChange={onChange}>
    <SelectTrigger aria-label={label} className="bill-select">
      {label==='Billing period'&&<CalendarDays/>}<SelectValue/>
    </SelectTrigger>
    <SelectContent className="bill-options" position="popper" sideOffset={5} align="end">
      {options.map(option=><SelectItem key={option} value={option}>{option}</SelectItem>)}
    </SelectContent>
  </Select>
}

export const Route=createFileRoute('/_authenticated/usage')({
  component:Usage,
  validateSearch:(search:Record<string,unknown>)=>({view:typeof search.view==='string'?search.view:undefined})
})
const sections=['Overview','Usage','Billing'] as const
const icons=[LayoutDashboard,Activity,CreditCard]
import {previewHosts} from 'arc-preview-build-card'
const agents=['Barnacle','Puddle','Scout','Zephyr','Luna']
const people=['Preview owner','Maya Patel','Alex Chen']
const models=['Claude Sonnet 4.5','GPT-5 mini','Gemini 2.5 Flash']
const money=(n:number)=>'$'+(n/100).toLocaleString('en-AU',{minimumFractionDigits:2,maximumFractionDigits:2})
const sum=(rows:{cost:number}[])=>rows.reduce((n,r)=>n+r.cost,0)
const services=['Server','Backups','Tokens'] as const
function splitCosts(rows:{service:string;cost:number}[]){
  const totals={Server:0,Backups:0,Tokens:0}
  for(const r of rows)totals[r.service as keyof typeof totals]+=r.cost
  return totals
}
// Fixed, reproducible sample statement. All arithmetic uses AUD cents.
const periods=['Oct','Nov','Dec'].map((month,i)=>{
  const days=[31,30,18][i]
  const daily=Array.from({length:days},(_,d)=>{
    const day=d+1
    const live=agents.filter((_,a)=>i*31+day>=[1,4,24,45,73][a])
    const rows=agents.flatMap((agent,a)=>{
      if(!live.includes(agent))return []
      const host=previewHosts.find(h=>h.members.some(m=>m.name===agent))!
      const peers=host.members.filter(m=>live.includes(m.name))
      const index=peers.findIndex(m=>m.name===agent)
      const share=(cents:number)=>Math.floor(cents/peers.length)+Number(index<cents%peers.length)
      const model=models[(a+d)%3]
      const person=people[(a+Math.floor(d/3))%3]
      const cost=Math.round([840,390,510,260,190][a]*(.22+((d*13+a*5+i)%19)/17)*(d%7===5?.3:1))
      // Illustrative split of the existing $10.91 daily charge.
      return [
        {day,agent,person,model,service:'Tokens',cost},
        {day,agent,person:'Workspace',model:null,service:'Server',cost:share(950)},
        {day,agent,person:'Workspace',model:null,service:'Backups',cost:share(141)}
      ]
    })
    return {day,rows,values:splitCosts(rows),cost:sum(rows)}
  })
  return {month,daily,rows:daily.flatMap(d=>d.rows),cost:sum(daily),topup:[125000,175000,150000][i]}
})
function AccountUsage(){
  const usage=useUsage()
  if(!usage.data)return <p role="status">{usage.isPending?'Loading usage…':'Usage is unavailable.'}</p>
  return <OriginalUsage usage={usage.data}/>
}

function AccountBilling({owner}:{owner:boolean}){
  const [legacy,setLegacy]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  async function manage(){
    if(!owner||busy)return
    setBusy(true)
    setError('')
    try{
      const result=await openBillingPortal()
      // Older workers can return several unrelated Stripe customers.
      if('boxes' in result){setLegacy(true);return}
      if(new URL(result.url).origin!=='https://billing.stripe.com')throw Error()
      window.location.assign(result.url)
    }catch{
      setError('Could not open Stripe. Try again or contact support.')
    }finally{setBusy(false)}
  }
  return <div className="account-bill">
    <header><h1>Usage &amp; Billing</h1><p>Payment methods, billing address, tax ID and invoices</p></header>
    <section><h2>Billing</h2>
      {!owner?<p>Only the organisation owner can manage billing.</p>:<>
        {legacy?<p role="status">This organisation still has separate billing accounts. <a className="underline" href="/support">Contact support</a> to manage billing or request invoices.</p>:
          <article className="ab-line"><span>Manage organisation billing and view invoices</span>
          <button disabled={busy} className="ab-primary ab-push" onClick={manage}>Open in Stripe ↗</button></article>}
        {error&&<p role="alert">{error}</p>}
      </>}
    </section>
  </div>
}

function Usage(){
  const me=useMe()
  const account=me.data?.accounts?.[0]
  const preview=demo||(account?.id==='c7k2mq'&&me.data?.email==='owner@example.test')
  const [compact,collapse]=useState(false)
  const [peek,reveal]=useState(false)
  const timer=useRef<number | undefined>(undefined)
  function hold(){window.clearTimeout(timer.current)}
  function leave(){hold();timer.current=window.setTimeout(()=>reveal(false),180)}
  function pin(){hold();collapse(false);reveal(false)}
  useEffect(()=>{
    function enter(){hold();if(compact)reveal(true)}
    window.addEventListener('usage-peek',enter)
    window.addEventListener('usage-leave',leave)
    window.addEventListener('usage-open',pin)
    return ()=>{
      hold()
      window.removeEventListener('usage-peek',enter)
      window.removeEventListener('usage-leave',leave)
      window.removeEventListener('usage-open',pin)
    }
  },[compact])
  const {view}=Route.useSearch()
  const navigate=Route.useNavigate()
  const page=!preview&&(view==='usage'||view==='activity')?'Overview':view==='credits'||view==='invoices'?'Billing':view==='activity'?'Usage':sections.find(label=>label.toLowerCase()===view)??'Overview'
  useEffect(()=>{
    if(view==='credits'||view==='invoices') navigate({search:{view:'billing'},hash:view,replace:true})
  },[view,navigate])
  function choose(label:typeof sections[number]){navigate({search:{view:label==='Overview'?undefined:label.toLowerCase()}})}
  const choices=preview?previewAgentChoices():[]
  const scope=useAgentScope(choices,()=>{})
  if(preview&&view==='original'){
    const october=periods[0]
    return <Page title="Usage" description="1 Oct 2026 – 31 Oct 2026 · Sample data">
      <div className="mx-auto max-w-3xl" id="original-usage">
        <OriginalUsage usage={{
          currency:'AUD',periodStart:'2026-10-01',periodEnd:'2026-10-31',
          included:{used:october.cost/100,limit:october.topup/100},
          daily:october.daily.map(d=>({date:'2026-10-'+String(d.day).padStart(2,'0'),cost:d.cost/100})),
          ownSubscription:{connected:false,claws:[]},byPerson:[],byClaw:[],byModel:[]
        }}/>
      </div>
    </Page>
  }
  return <Page fluid title="Usage & Billing" contentClassName="oc-customize">
    <div className="oc-workspace billing-demo" data-compact={compact} data-peek={peek}>
      <aside id="usage-sidebar" onPointerEnter={hold} onPointerLeave={leave}>
        <header><strong>Usage &amp; Billing</strong>{page==='Usage'&&scope.picker}<button className="oc-fold" aria-label={compact?'Pin Usage sidebar':'Collapse Usage sidebar'} onClick={()=>compact?pin():collapse(true)}><PanelLeft/></button></header>
        <nav aria-label="Usage & Billing">{sections.map((label,i)=>{if(!preview&&label==='Usage')return null;const Icon=icons[i];return <button key={label} aria-pressed={page===label} onClick={()=>{choose(label)}}><Icon/>{label}</button>})}</nav>
      </aside>
      <div className="oc-content" key={page}>
        {!preview?(!account?<p role="status">{me.isPending?'Loading account…':'Account unavailable.'}</p>:page==='Billing'?<AccountBilling key={account.id} owner={account.role==='owner'}/>:<AccountUsage/>):page==='Usage'?<div className="bill-wrap" data-view={page}>
          <div className="oc-heading"><div><h2>Usage</h2><p>Sample sessions · Through 18 Dec 2026</p></div></div>
          <UsageAnalytics key={scope.id} agentId={scope.id} choices={choices}/>
        </div>:<BillingPage overview={page==='Overview'}/>}
      </div>
    </div>
  </Page>
}

const invoiceRanges=['All dates','Today','Last 7 days','Last 30 days','This month','Last month','Custom']
function InvoiceTable(){
  const [sort,order]=useState({field:'Date (UTC)',asc:false})
  const [statuses,filter]=useState<string[]>([])
  const [dates,setDates]=useState(['All dates','',''])
  const [range,choose]=useState('')
  const [start,end]=dates[0]==='Custom'?dates.slice(1):[
    ['',''],['12-18','12-18'],['12-12','12-18'],['11-19','12-18'],['12-01','12-18'],['11-01','11-30']
  ][invoiceRanges.indexOf(dates[0])].map(d=>d&&'2026-'+d)
  const rows=periods.map((p,i)=>({...p,date:'2026-'+(10+i)+'-01',status:'Paid'}))
    .filter(r=>(!start||r.date>=start)&&(!end||r.date<=end)&&(!statuses.length||statuses.includes(r.status)))
    .sort((a,b)=>(sort.asc?1:-1)*(sort.field==='Amount'?a.topup-b.topup:a.date.localeCompare(b.date)))
  const Arrow=sort.asc?ArrowUp:ArrowDown
  return <section id="invoices">
    <div className="ab-title"><h2>Invoices</h2>
      <button className="ab-push" onClick={()=>choose(dates[0])}><CalendarDays/>{dates[0]==='Custom'?start+' – '+end:dates[0]}<ChevronDown/></button>
      <DropdownMenu><DropdownMenuTrigger aria-label="Filter invoices"><ListFilter/>{statuses.join(', ')||'All statuses'}</DropdownMenuTrigger>
        <DropdownMenuContent align="end">{['Paid','Unpaid','To be charged','Failed'].map(s=>
          <DropdownMenuCheckboxItem key={s} checked={statuses.includes(s)} onCheckedChange={checked=>filter(checked?[...statuses,s]:statuses.filter(x=>x!==s))}>{s}</DropdownMenuCheckboxItem>)}</DropdownMenuContent>
      </DropdownMenu>
      <DropdownMenu><DropdownMenuTrigger aria-label="More actions for invoices"><Ellipsis/></DropdownMenuTrigger>
        <DropdownMenuContent align="end"><DropdownMenuItem asChild><a download href="/sample-invoices.zip"><Download/>Download all invoices</a></DropdownMenuItem></DropdownMenuContent>
      </DropdownMenu>
    </div>
    <Dialog open={!!range} onOpenChange={v=>{if(!v)choose('')}}><DialogContent className="ab-modal">
      <DialogTitle>Date range</DialogTitle><DialogDescription>Filter invoices by date (UTC).</DialogDescription>
      <form onSubmit={e=>{
        e.preventDefault()
        const data=new FormData(e.currentTarget)
        const from=String(data.get('from')),to=String(data.get('to'))
        if(range==='Custom'&&from>to)return toast.warning('Choose an end date on or after the start date.')
        setDates([range,from,to]);choose('')
      }}>
        <div className="ab-line">{invoiceRanges.map(s=><button type="button" key={s} aria-pressed={range===s} onClick={()=>choose(s)}>{s}</button>)}</div>
        {range==='Custom'&&<><label>From<input name="from" type="date" required defaultValue={start}/></label><label>To<input name="to" type="date" required defaultValue={end}/></label></>}
        <button className="ab-primary">Apply</button>
      </form>
    </DialogContent></Dialog>
    <div className="ab-table"><table aria-label="Invoices"><thead><tr>
      {['Date (UTC)','Type','Reference','Status','Amount','Actions'].map(field=><th key={field} aria-sort={sort.field===field?sort.asc?'ascending':'descending':undefined}>
        {field==='Amount'||field==='Date (UTC)'?<button className="ab-text" onClick={()=>order({field,asc:sort.field===field&&!sort.asc})}>{field}{sort.field===field&&<Arrow/>}</button>:field}</th>)}
    </tr></thead><tbody>
      {rows.map(r=><tr key={r.date}><td>1 {r.month} 2026 {r.month==='Dec'&&<small>Latest</small>}</td><td>Credits</td><td>INV-{r.date.slice(0,7)}</td><td><small>{r.status}</small></td><td>A{money(r.topup)}</td>
        <td><DropdownMenu><DropdownMenuTrigger aria-label={'Actions for invoice '+r.month}><Ellipsis/></DropdownMenuTrigger>
          <DropdownMenuContent align="end"><DropdownMenuItem asChild><a download href={'/sample-invoice-'+r.month+'.pdf'}><Download/>Download invoice</a></DropdownMenuItem></DropdownMenuContent>
        </DropdownMenu></td></tr>)}
      {!rows.length&&<tr><td colSpan={6}>No invoices match these filters.</td></tr>}
    </tbody></table></div>
  </section>
}

function BillingPage({overview}:{overview:boolean}){
  const [filters,update]=useState(initialFilters)
  const [panel,open]=useState('')
  const [history,showHistory]=useState(location.hash==='#credits')
  const [profile,setProfile]=useState({name:'Harbour Studio',email:'billing@harbour.example',address:'12 Harbour Lane',line2:'',city:'Adelaide',region:'SA',postal:'5000',country:'AU',taxType:'none',taxId:''})
  const [cards,setCards]=useState(['Visa •••• 4242'])
  const [limit,setLimit]=useState(0)
  const [auto,setAuto]=useState({enabled:false,threshold:10,amount:20})
  const [buy,setBuy]=useState(20)
  const [renew,setRenew]=useState(true)
  const balance=periods.reduce((n,p)=>n+p.topup-p.cost,0)
  const purchasing=panel==='Buy credits'
  const managing=panel==='Manage plan'
  const adding=panel==='Add payment method'
  const editing=panel==='Billing information'
  const limits=panel==='Monthly additional usage limit'
  const topup=panel==='Automatic top-ups'
  const [enabled,toggle]=useState(false)
  const [more,setMore]=useState(false)
  const spare=cards.includes('Visa •••• 4242')?'Mastercard •••• 4444':'Visa •••• 4242'
  function begin(title:string){toggle(auto.enabled);setBuy(20);open(title)}
  return <div className="account-bill">
    <header><h1>Usage &amp; Billing</h1><p>{overview?'Requests, tokens and spend across this workspace.':'Your plan, payment details and invoices.'}</p></header>
    <section>
      {overview?<div className="sp-tools sp-top"><SpendFilters filters={filters} update={update}/></div>:<h2>Overview</h2>}
      <div className="ab-pair">
        <article>
          <div className="ab-line">{overview?<strong>Weekly included usage</strong>:<><strong>{more?'Team':'Pro'}</strong><span>{renew?'Renews':'Ends'} 1 Jan 2027</span></>}
            <DropdownMenu modal={false}><DropdownMenuTrigger className="ab-push" aria-label="More plan actions"><Ellipsis/></DropdownMenuTrigger>
              <DropdownMenuContent align="end"><DropdownMenuItem onSelect={()=>begin('Manage plan')}>Manage plan</DropdownMenuItem></DropdownMenuContent>
            </DropdownMenu>
            <button className="ab-primary" onClick={()=>begin(more?'Manage plan':'Upgrade')}>{more?'Manage plan':'Upgrade'}</button>
          </div>
          <div className="ab-line"><span><b>42%</b> used</span>{!overview&&<span className="ab-push">Resets 24 Dec 2026 (UTC)</span>}</div>
          <progress aria-label="Weekly included usage" value={42} max={100}/>
          <footer>{overview?<div style={{textAlign:'right'}}>Resets 24 Dec 2026 (UTC)</div>:'Weekly included usage'}</footer>
        </article>
        <article>
          <div className="ab-line"><strong>Additional usage</strong><button className="ab-push" onClick={()=>begin('Automatic top-ups')}>Auto top-up{auto.enabled?' · On':''}</button><button className="ab-primary" onClick={()=>begin('Buy credits')}>Buy credits</button></div>
          <div className="ab-line"><span><b>{money(periods[2].cost)}</b> used this month</span><span className="ab-push">Resets 1 Jan 2027 (UTC) · <button className="ab-text" onClick={()=>begin('Monthly additional usage limit')}>{limit?money(limit)+' limit':'Set monthly limit'}</button></span></div>
          <footer><button className="ab-text ab-balance" aria-expanded={history} onClick={()=>showHistory(!history)}>Credit balance <span>{money(balance)}</span></button></footer>
        </article>
      </div>
      {overview&&<p className="sp-note">Included usage is applied before credits. Computer costs are split evenly across hosted agents. Sample charges in AUD through 18 Dec 2026.</p>}
      {history&&<div className="bill-wrap"><CreditHistory/></div>}
    </section>
    {overview?<SpendOverview filters={filters}/>:<>
    <section>
      <div className="ab-title"><h2>Payment details</h2><button onClick={()=>begin('Add payment method')}>Add payment method</button></div>
      {cards.map((card,i)=><article key={card} className="ab-card">
        <div className="ab-line"><b>{card}</b>{i===0?<small className="ab-push">Default</small>:<>
          <button className="ab-push" onClick={()=>setCards([card,cards[0]])}>Make default</button><button onClick={()=>setCards([cards[0]])}>Remove</button></>}</div>
        <p>{card.startsWith('Visa')?'Expires 09/2029 · Added Sep 13, 2026':'Expires 06/2030 · Added Dec 18, 2026'}</p>
        {cards.length===1&&<footer>Add another card before removing this one.</footer>}
      </article>)}
    </section>
    <section>
      <div className="ab-title"><div><h2>Billing information</h2><p>Details used on your Arc Forge invoices.</p></div><button onClick={()=>begin('Billing information')}>Edit</button></div>
      <dl>
        <div><dt>Name</dt><dd>{profile.name}</dd></div>
        <div><dt>Invoice email</dt><dd>{profile.email}</dd></div>
        <div><dt>Billing address</dt><dd>{[profile.address,profile.line2,[profile.city,profile.region,profile.postal].filter(Boolean).join(' '),profile.country].filter(Boolean).join(', ')}</dd></div>
        {profile.taxId&&<div><dt>Tax ID (ABN)</dt><dd>{profile.taxId}</dd></div>}
      </dl>
    </section>
    <InvoiceTable/></>}
    <Dialog open={!!panel} onOpenChange={v=>{if(!v)open('')}}><DialogContent className={editing?'ab-modal ab-edit':'ab-modal'}>
      <DialogTitle>{editing?'Edit billing information':panel}</DialogTitle>
      <DialogDescription>{editing?'Preview only. Changes won’t be sent to Stripe.':'Preview only. Changes are temporary and no payment will be taken.'}</DialogDescription>
      <form key={panel} onSubmit={e=>{
        e.preventDefault()
        const data=new FormData(e.currentTarget)
        if(editing){
          const field=(key:string)=>String(data.get(key)??'').trim()
          const taxId=field('taxId'),taxType=field('taxType')
          if(taxId&&taxType!=='abn')return toast.error('Choose a tax ID type.')
          setProfile({...profile,name:field('name'),address:field('address'),line2:field('line2'),city:field('city'),region:field('region'),postal:field('postal'),taxType,taxId})
        }
        if(editing)toast.success('Billing details updated in preview')
        if(limits)setLimit(Math.round(Number(data.get('limit'))*100))
        if(topup||purchasing)setAuto(enabled?{enabled,threshold:Number(data.get('threshold')),amount:Number(data.get('amount'))}:{...auto,enabled})
        if(purchasing)toast('Preview purchase of '+money(Math.round(buy*100))+' · No charge made')
        if(adding&&cards.length===1)setCards([...cards,spare])
        if(managing)setRenew(!renew)
        if(panel==='Upgrade')setMore(true)
        open('')
      }}>
        {editing&&<>
          <label>Name<input autoFocus name="name" required pattern=".*\S.*" defaultValue={profile.name}/></label>
          <div>Invoice email<span>{profile.email}</span><small>Changing the invoice email isn’t available yet.</small></div>
          <label>Address<input name="address" defaultValue={profile.address}/></label>
          <label>Address line 2 (optional)<input name="line2" defaultValue={profile.line2}/></label>
          <div className="ab-pair-fields">
            <label>City<input name="city" defaultValue={profile.city}/></label>
            <label>State or region<input name="region" defaultValue={profile.region}/></label>
            <label>Postal code<input name="postal" defaultValue={profile.postal}/></label>
            <div>Country<span>{profile.country}</span></div>
          </div>
          <small>Invoice tax depends on the billing country, so you can’t change it here.</small>
          <div>Tax ID type
            <Select name="taxType" defaultValue={profile.taxType}>
              <SelectTrigger aria-label="Tax ID type"><SelectValue/></SelectTrigger>
              <SelectContent><SelectItem value="none">Choose a type</SelectItem><SelectItem value="abn">Australian Business Number (ABN)</SelectItem></SelectContent>
            </Select>
          </div>
          <label>Tax ID (optional)<input name="taxId" placeholder="12345678912" defaultValue={profile.taxId}/></label>
        </>}
        {limits&&<label>Monthly spend limit for additional usage (AUD)<input name="limit" type="number" min="0" step=".01" defaultValue={limit/100||''} placeholder="0"/></label>}
        {purchasing&&<><label>Amount (AUD)<input type="number" min="1" step=".01" required value={buy||''} onChange={e=>setBuy(Number(e.target.value))}/></label>
          <div className="ab-line">{[20,50,100,250].map(n=><button key={n} type="button" aria-pressed={buy===n} onClick={()=>setBuy(n)}>${n}</button>)}</div></>}
        {(purchasing||topup)&&<><label><input type="checkbox" role="switch" checked={enabled} onChange={e=>toggle(e.target.checked)}/> Automatic top-up</label>
          {enabled&&<><label>Top up when balance is below (AUD)<input type="number" name="threshold" required min="1" defaultValue={auto.threshold}/></label>
          <label>Top up amount (AUD)<input type="number" name="amount" required min="1" defaultValue={auto.amount}/></label></>}</>}
        {adding&&<p>{cards.length===1?'Add sample card · '+spare:'Both sample cards are already added.'}</p>}
        {managing&&<p>{more?'Team · $89':'Pro · $42'} per month · {renew?'Renews':'Ends'} 1 Jan 2027</p>}
        {panel==='Upgrade'&&<p>Switch from Pro ($42/month) to Team ($89/month).</p>}
        <div className="ab-line"><button type="button" className="ab-push" onClick={()=>open('')}>Cancel</button>
          <button className="ab-primary" type="submit">{adding?cards.length===1?'Add card':'Done':purchasing?'Preview purchase':managing?renew?'Cancel renewal':'Resume renewal':panel==='Upgrade'?'Upgrade':'Save'}</button></div>
      </form>
    </DialogContent></Dialog>
  </div>
}


const initialFilters={from:'2026-12-01',to:'2026-12-18',Product:'',Model:'',Agent:'',Person:'','Usage type':''}
type Filters=typeof initialFilters
const dimensions={Product:['Tokens','Computers'],'Usage type':['Server','Backups','Metered AI'],Model:models,Agent:agents,Person:people}
const keys=Object.keys(dimensions) as (keyof typeof dimensions)[]
const palettes=['#ff6437','#589bff','#af83ff','#40c799','#f6bf56']
const dayMs=86400000
const iso=(ms:number)=>new Date(ms).toISOString().slice(0,10)
const shortDay=(date:string)=>new Date(date).toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'})
const presets:Record<string,string[]>={
  'All dates':['2026-10-01','2026-12-18'],Today:['2026-12-18','2026-12-18'],
  'Last 7 days':['2026-12-12','2026-12-18'],'Last 30 days':['2026-11-19','2026-12-18'],
  'This month':['2026-12-01','2026-12-18'],'Last month':['2026-11-01','2026-11-30']
}
function matching(f:Filters){
  return spendRows.filter(r=>r.date>=f.from&&r.date<=f.to&&(!f.Product||r.product===f.Product)&&
    (!f.Model||r.model===f.Model)&&(!f.Agent||r.agent===f.Agent)&&(!f.Person||r.person===f.Person)&&
    (!f['Usage type']||r.usageType===f['Usage type']))
}
function SpendFilters({filters:f,update,events=false}:{filters:Filters;update:(v:Filters)=>void;events?:boolean}){
  const [draft,setDraft]=useState(f)
  const [modal,show]=useState('')
  const active=keys.filter(k=>f[k])
  const label=shortDay(f.from)+(f.to===f.from?'':' – '+shortDay(f.to))+' 2026 (UTC)'
  const dates=modal==='Date range'
  return <>
    <button onClick={()=>{setDraft(f);show('Date range')}}><CalendarDays/>{label}<ChevronDown/></button>
    <button aria-label={events?'Filter usage events':'Filter usage'} onClick={()=>{setDraft(f);show(events?'Filter usage events':'Filter usage')}}><ListFilter/>{active.map(k=>f[k]).join(' · ')}</button>
    <Dialog open={!!modal} onOpenChange={v=>{if(!v)show('')}}><DialogContent className="ab-modal">
      <DialogTitle>{modal}</DialogTitle><DialogDescription>{dates?'Select dates in UTC.':'Choose which workspace charges to include.'}</DialogDescription>
      <form onSubmit={e=>{e.preventDefault();update(draft);show('')}}>
        {dates?<><div className="ab-line">{Object.entries(presets).map(([name,[from,to]])=><button type="button" key={name} aria-pressed={draft.from===from&&draft.to===to} onClick={()=>setDraft({...draft,from,to})}>{name}</button>)}</div>
          {(['from','to'] as const).map(k=><label key={k}>{k==='from'?'From':'To'}<input type="date" required min={k==='from'?'2026-10-01':draft.from} max="2026-12-18" value={draft[k]} onChange={e=>setDraft({...draft,[k]:e.target.value})}/></label>)}</>:
          keys.map(k=><div key={k}>{k}<UsageSelect label={k} options={['All',...dimensions[k]]} value={draft[k]||'All'} onChange={v=>setDraft({...draft,[k]:v==='All'?'':v})}/></div>)}
        <div className="ab-line">{!dates&&<button type="button" onClick={()=>setDraft({...initialFilters,from:f.from,to:f.to})}>Reset</button>}<button className="ab-primary ab-push">Apply</button></div>
      </form>
    </DialogContent></Dialog>
  </>
}
function SpendExport({label,rows}:{label:string;rows:(string|number)[][]}){
  function download(){
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([rows.map(row=>row.join(',')).join('\n')],{type:'text/csv'}))
    a.download=label.replaceAll(' ','-')+'.csv'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return <DropdownMenu><DropdownMenuTrigger className="ab-push" aria-label={'More actions for '+label}><Ellipsis/></DropdownMenuTrigger>
    <DropdownMenuContent align="end"><DropdownMenuItem onSelect={download}><Download/>Export CSV</DropdownMenuItem></DropdownMenuContent>
  </DropdownMenu>
}
function spendSeries(f:Filters,group:keyof typeof dimensions,interval:string){
  function bucket(date:string,time:string){
    if(interval==='Hour')return date+'T'+time.slice(0,2)+':00'
    if(interval==='Month')return date.slice(0,7)+'-01'
    if(interval==='Week')return iso(Math.max(Date.parse(f.from),Date.parse(date)-(new Date(date).getUTCDay()+6)%7*dayMs))
    return date
  }
  const data=new Map<string,Record<string,number>>()
  const groups=new Set<string>()
  for(let ms=Date.parse(f.from);ms<=Date.parse(f.to);ms+=dayMs){
    for(let h=0;h<(interval==='Hour'?24:1);h++)data.set(bucket(iso(ms),String(h).padStart(2,'0')),{})
  }
  for(const r of matching(f)){
    const key={Product:r.product,'Usage type':r.usageType,Model:r.model,Agent:r.agent,Person:r.model?r.person:null}[group]
    if(!key)continue
    const point=data.get(bucket(r.date,r.time))!
    point[key]=(point[key]||0)+r.cost
    groups.add(key)
  }
  const names=dimensions[group].filter(k=>groups.has(k))
  const points=Array.from(data,([stamp,values])=>({
    stamp,label:interval==='Month'?shortDay(stamp).slice(2):shortDay(stamp.slice(0,10))+(interval==='Hour'?' '+stamp.slice(11):''),
    ...Object.fromEntries(names.map(n=>[n,(values[n]||0)/100]))
  }))
  return {names,points}
}

function SpendOverview({filters}:{filters:Filters}){
  const [group,setGroup]=useState<keyof typeof dimensions>('Product')
  const [interval,setInterval]=useState('Day')
  const rows=matching(filters)
  const costs=splitCosts(rows)
  const {names,points}=spendSeries(filters,group,interval)
  const color=(n:string)=>palettes[dimensions[group].indexOf(n)]
  return <>
    <div className="sp-summary">{([['Total spend',sum(rows)],['Tokens',costs.Tokens],['Computers',costs.Server+costs.Backups]] as const).map(([label,value])=>
      <article key={label}><h3>{label}</h3><b>{money(value)}</b></article>)}</div>
    <section className="sp-chart">
      <h2>Spend per {interval.toLowerCase()}</h2>
      <div className="sp-tools">Group by <UsageSelect label="Group by" value={group} options={keys} onChange={v=>setGroup(v as keyof typeof dimensions)}/>
        <DropdownMenu><DropdownMenuTrigger aria-label={'Chart interval: '+interval}><Clock/>{interval}<ChevronDown/></DropdownMenuTrigger>
          <DropdownMenuContent>{['Hour','Day','Week','Month'].map(v=><DropdownMenuItem key={v} onSelect={()=>setInterval(v)}>{v}</DropdownMenuItem>)}</DropdownMenuContent>
        </DropdownMenu>
        <SpendExport label="chart" rows={[[interval+' (UTC)',...names.map(n=>n+' (AUD)')],...points.map(p=>[p.stamp,...names.map(n=>Number(Reflect.get(p,n)).toFixed(2))])]}/>
      </div>
      <div className="sp-plot">
        {names.length?<><ResponsiveContainer width="100%" height={240}>
          <AreaChart data={points} margin={{top:8,left:0,right:20,bottom:0}}>
            <XAxis dataKey="label" tickLine={false} minTickGap={12} stroke="var(--border)" tick={{fill:'var(--ab-muted)',fontSize:11}}/>
            <YAxis width={42} tickFormatter={v=>'$'+v} stroke="var(--border)" tick={{fill:'var(--ab-muted)',fontSize:11}}/>
            <Tooltip formatter={v=>money(Math.round(Number(v)*100))} contentStyle={{borderRadius:12,background:'var(--background)',border:'1px solid var(--border)'}}/>
            {names.map(n=><Area key={n} type="linear" dataKey={n} stroke={color(n)} strokeWidth={1.6} fill={color(n)} fillOpacity={.06} isAnimationActive={false} dot={points.length===1}/>)}
          </AreaChart>
        </ResponsiveContainer>
        <div className="sp-key">{names.map(n=><span key={n}><i style={{background:color(n)}}/>{n}</span>)}</div></>:<p>No spend matches this selection.</p>}
      </div>
      <p className="sp-note">{group==='Model'||group==='Person'?'Only token charges are attributed to a model or person.':'Computers includes servers and backups. External subscriptions are excluded.'}</p>
    </section>
    <SpendEvents key={JSON.stringify(filters)} initial={filters}/>
  </>
}

function SpendEvents({initial}:{initial:Filters}){
  const [f,update]=useState(initial)
  const [limit,resize]=useState(20)
  const [page,go]=useState(0)
  const rows=matching(f)
  return <section className="sp-events">
    <h2>Usage events</h2>
    <div className="sp-tools"><SpendFilters events filters={f} update={v=>{update(v);go(0)}}/>
      <SpendExport label="usage events" rows={[['Date (UTC)','Product','Usage type','Agent','Person','Model','Tokens','Cost (AUD)'],...rows.map(r=>[r.date+' '+r.time,r.product,r.usageType,r.agent,r.person,r.model||'',r.tokens,(r.cost/100).toFixed(2)])]}/>
    </div>
    <div className="ab-table"><table aria-label="Usage events"><thead><tr>{['Date (UTC)','Product','Usage type','Model','Tokens','Cost'].map(n=><th key={n}>{n}</th>)}</tr></thead>
      <tbody>{rows.slice(page*limit,(page+1)*limit).map(r=><tr key={r.date+r.agent+r.service}>
        <td>{shortDay(r.date)} 2026, {r.time}</td><td>{r.product}<div>{r.agent}</div></td><td>{r.usageType}</td><td>{r.model||'–'}{r.model&&<div>{r.person}</div>}</td>
        <td title={r.tokens?r.tokens.toLocaleString():undefined}>{r.tokens?compactCount(r.tokens):'–'}</td><td>{money(r.cost)}</td></tr>)}
        {!rows.length&&<tr><td colSpan={6}>No usage events match these filters.</td></tr>}
      </tbody></table></div>
    <div className="sp-tools"><UsageSelect label="Rows per page" options={[20,50,100,250].map(n=>'Displaying '+n)} value={'Displaying '+limit} onChange={v=>{resize(Number(v.split(' ')[1]));go(0)}}/>
      <span className="ab-push">Page {page+1}</span><button disabled={!page} aria-label="Previous page" onClick={()=>go(page-1)}><ChevronLeft/></button><button disabled={(page+1)*limit>=rows.length} aria-label="Next page" onClick={()=>go(page+1)}><ChevronRight/></button>
    </div>
  </section>
}
const providers=[
  {name:'OpenAI',plan:'ChatGPT Plus',icon:'openai',limits:[['5 hours',68,'2h 14m'],['Weekly',42,'Mon, 21 Dec']]},
  {name:'Anthropic',plan:'Claude Pro',icon:'anthropic',limits:[['5 hours',31,'48m'],['Weekly',76,'Wed, 23 Dec']]}
] as const
const tokenTypes=['Input','Output','Cache read','Cache write']
const compactCount=(n:number)=>n.toLocaleString('en-AU',{notation:'compact',maximumFractionDigits:2})
const sessionTitles=['Prepare the release notes','Review pull requests','Summarise customer feedback','Check overnight jobs','Draft a weekly report','Research integration options']
// Fixed snapshot. Provider subscriptions are separate from the workspace credit ledger.
const usageDays=periods.slice(1).flatMap(p=>p.daily.map(d=>({...d,date:d.day+' '+p.month}))).slice(-30)
const usageSessions=usageDays.flatMap((d,i)=>d.rows.filter(r=>r.service==='Tokens').flatMap(r=>{
  const a=agents.indexOf(r.agent)
  const provider=(i+a)%2
  return [false,true].map(external=>{
    const seed=1+(i*17+a*23+(external?13:0))%31
    const input=external?12000+seed*2800:r.cost*630
    const tokens=[input,Math.round(input*.16),input*(seed%4+1),external&&!provider?0:Math.round(input*.12)]
    // Illustrative AUD per million tokens. These are comparison values only.
    const rates=external?(provider?[4.5,22.5,.45,5.625]:[2,16,.2,0]):[[4.5,22.5,.45,5.625],[.38,3,.038,0],[.45,3.75,.045,0]][models.indexOf(r.model!)]
    return {date:d.date,agent:r.agent,person:r.person,source:external?providers[provider].name:'Arc Forge',
      model:external?(provider?'Claude Sonnet 4.5':'GPT-5.1'):r.model!,title:sessionTitles[(i+a+(external?3:0))%sessionTitles.length],
      tokens,values:tokens.map((v,j)=>v*rates[j]/10000),messages:seed+5,tools:seed*2,charge:external?0:r.cost}
  })
}))
const totalOf=(values:number[])=>values.reduce((a,b)=>a+b,0)
// Daily ledger entries get illustrative posting times for the hourly preview.
const spendRows=periods.flatMap((p,i)=>p.rows.map(r=>{
  const date='2026-'+(10+i)+'-'+String(r.day).padStart(2,'0')
  const a=agents.indexOf(r.agent)
  const hour=r.model?(r.day*7+a*3)%24:r.service==='Server'?0:2
  const time=String(hour).padStart(2,'0')+':'+String(5+a*9).padStart(2,'0')
  const session=usageSessions.find(s=>s.date===r.day+' '+p.month&&s.agent===r.agent&&s.source==='Arc Forge')
  return {...r,date,time,usageType:r.model?'Metered AI':r.service,product:r.model?'Tokens':'Computers',tokens:r.model?(session?totalOf(session.tokens):r.cost*1890):0}
})).sort((a,b)=>(b.date+b.time).localeCompare(a.date+a.time))
function UsageAnalytics({agentId,choices}:{agentId:string;choices:ReturnType<typeof previewAgentChoices>}){
  const [range,setRange]=useState(7)
  const [estimate,setEstimate]=useState(false)
  const [source,setSource]=useState('All providers')
  const [search,setSearch]=useState('')
  const [hover,setHover]=useState('')
  const [limit,setLimit]=useState(5)
  const days=usageDays.slice(-range)
  const label=(agent:string)=>choices.find(c=>c.id==='example-'+agent.toLowerCase())?.name??agent
  type Session=typeof usageSessions[number]
  const scoped=usageSessions.filter(s=>!agentId||agentId==='example-'+s.agent.toLowerCase())
  const sessions=scoped.filter(s=>days.some(d=>d.date===s.date)&&(source==='All providers'||s.source===source)&&
    [label(s.agent),s.title,s.model,s.person,s.source].join(' ').toLowerCase().includes(search.trim().toLowerCase())).reverse()
  const display=(n:number)=>estimate?money(Math.round(n)):compactCount(n)
  const parts=(list:Session[])=>tokenTypes.map((_,j)=>totalOf(list.map(s=>(estimate?s.values:s.tokens)[j])))
  const daily=days.map(d=>({date:d.date,parts:parts(sessions.filter(s=>s.date===d.date))}))
  const ceiling=Math.max(1,...daily.map(d=>totalOf(d.parts)))
  const current=daily.find(d=>d.date===hover)
  const totals=current?.parts??parts(sessions)
  const metered=totalOf(scoped.filter(s=>s.date.endsWith('Dec')).map(s=>s.charge))
  function exportRows(){
    const csv=[['Date','Agent','Person','Provider','Model',...tokenTypes,'Arc Forge token charges (AUD)'],...sessions.map(s=>
      [s.date+' 2026',s.agent,s.person,s.source,s.model,...s.tokens,(s.charge/100).toFixed(2)])]
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob([csv.map(row=>row.join(',')).join('\n')],{type:'text/csv'}))
    link.download='sample-sessions.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  return <>
    <div className="u-providers">
      {providers.map(p=><section key={p.name}>
        <header><img src={'/plugin-icons/'+p.icon+'.png'} alt=""/><strong>{p.name}</strong><small>{p.plan}</small></header>
        {p.limits.map(([window,left,reset])=><div className="u-limit" key={window}>
          <div>{window}<b>{left}% left</b></div><meter min={0} max={100} value={left} aria-label={p.name+' '+window+' remaining'}/>
          <small>Resets {reset.includes(',')?'':'in '}{reset}</small>
        </div>)}
      </section>)}
      <section><header><Wallet/><strong>Arc Forge</strong><small>Credits</small></header>
        <small>Token charges · 1–18 Dec</small><strong className="u-amount">{money(metered)}</strong>
        <small>{agentId?choices.find(c=>c.id===agentId)?.name:'All agents'} · AUD</small>
      </section>
    </div>
    <small>Sample limits at 10 pm on 18 Dec. Agents share subscription limits. Personal subscription usage adds no Arc Forge charges.</small>
    <div className="u-toolbar">
      <div className="u-switch">{[1,7,30].map(n=><button key={n} aria-pressed={range===n} onClick={()=>{setRange(n);setLimit(5)}}>{n===1?'1 day':n+' days'}</button>)}</div>
      <UsageSelect label="Provider" value={source} options={['All providers','OpenAI','Anthropic','Arc Forge']} onChange={v=>{setSource(v);setLimit(5)}}/>
      <input type="search" placeholder="Filter sessions…" aria-label="Filter sessions" value={search} onChange={e=>{setSearch(e.target.value);setLimit(5)}}/>
      <button disabled={!sessions.length} onClick={exportRows}><Download/>Export</button>
    </div>
    <div className="u-metrics">{[
      [sessions.length,'Sessions'],[totalOf(sessions.map(s=>s.messages)),'Messages'],[totalOf(sessions.map(s=>s.tools)),'Tool calls'],[compactCount(totalOf(sessions.map(s=>totalOf(s.tokens)))),'Tokens']
    ].map(([n,name])=><span key={name}><b>{n}</b> {name}</span>)}</div>
    {!sessions.length?<section>No sessions match these filters.</section>:<>
      <section className="u-chart">
        <header><strong>{estimate?'Daily estimated value':'Daily tokens'}</strong><div className="u-switch">
          <button aria-pressed={!estimate} onClick={()=>setEstimate(false)}>Tokens</button>
          <button aria-pressed={estimate} onClick={()=>setEstimate(true)}>Estimated value</button>
        </div></header>
        {estimate&&<p>Illustrative API rates in AUD. This comparison includes subscription activity and is never added to your bill.</p>}
        <div className="u-legend"><b>{current?.date??(days[0].date+' – 18 Dec')} · {display(totalOf(totals))}</b>{tokenTypes.map((name,i)=><small key={name}><i/>{name} {display(totals[i])}</small>)}</div>
        <div className="u-bars" onPointerLeave={()=>setHover('')}>{daily.map((d,i)=>
          <button key={d.date} aria-label={d.date+' '+display(totalOf(d.parts))} onPointerEnter={()=>setHover(d.date)} onFocus={()=>setHover(d.date)} onBlur={()=>setHover('')} data-dim={!!current&&current!==d}>
            {d.parts.map((n,j)=><i key={j} style={{height:n/ceiling*100+'%'}}/>)}
            {(i%(range===30?5:1)===0||i===range-1)&&<small>{d.date}</small>}
          </button>)}</div>
      </section>
      <div className="u-insights">{(['model','agent','person'] as const).map(key=>{
        const names=[...new Set(sessions.map(s=>s[key]))]
        const stats=names.map(name=>({name,n:totalOf(parts(sessions.filter(s=>s[key]===name)))})).sort((a,b)=>b.n-a.n)
        return <section key={key}><strong>{{model:'Models',agent:'Agents',person:'People'}[key]}</strong>
          {stats.map(({name,n})=><div className="u-stat" key={name}><span>{key==='agent'?label(name):name}</span><small>{display(n)}</small><i style={{width:n/stats[0].n*100+'%'}}/></div>)}
        </section>
      })}</div>
      <section className="u-sessions"><header><strong>Sessions</strong><small>{sessions.length} results</small></header>
        {sessions.slice(0,limit).map(s=><details key={s.date+s.agent+s.source}>
          <summary className="bill-row"><ChevronDown/><span>{s.title}<small>{s.date} · {label(s.agent)} · {s.model}</small></span><b>{display(totalOf(estimate?s.values:s.tokens))}</b></summary>
          <p>{s.person} · {s.messages} messages · {s.tools} tool calls</p>
          <small>{s.charge?'Arc Forge credits · '+money(s.charge)+' charged':s.source+' subscription · No Arc Forge charge'}</small>
        </details>)}
        {sessions.length>limit&&<button onClick={()=>setLimit(limit+10)}>Show more sessions</button>}
      </section>
    </>}
  </>
}


const creditDays=periods.flatMap(p=>p.daily.map(d=>({
  date:d.day+' '+p.month,cost:d.cost,rows:d.rows,deposit:d.day===1?p.topup:0
})))
const ranges=[7,30,90,Infinity]
function CreditHistory(){
  const [range,setRange]=useState(30)
  const daily=creditDays.slice(-range)
  const balance=periods.reduce((n,p)=>n+p.topup-p.cost,0)
  const spent=sum(daily)
  const deposits=daily.filter(d=>d.deposit)
  const opening=balance+spent-deposits.reduce((n,d)=>n+d.deposit,0)
  const totals=splitCosts(daily.flatMap(d=>d.rows))
  return <section id="credits" aria-label="Credits">
    <header><strong>Credits</strong>
      <div className="u-switch" role="group" aria-label="Credit period">
        {ranges.map(n=><button key={n} aria-pressed={range===n} onClick={()=>setRange(n)}>{n===Infinity?'All time':'Last '+n+' days'}</button>)}
      </div>
    </header>
    <CreditTrend key={range} daily={daily} balance={balance} cost={spent}/>
    <details className="credit-details"><summary><ChevronDown/>Breakdown</summary>
      <div className="bill-row"><span>Opening balance</span><b>{money(opening)}</b></div>
      {deposits.map(d=><div key={d.date} className="bill-row"><span>Credit purchase · {d.date}</span><b>+{money(d.deposit)}</b></div>)}
      {services.map(service=><div key={service} className="bill-row"><span>{service}</span><b>−{money(totals[service])}</b></div>)}
      <div className="bill-row"><strong>Balance on {daily[daily.length-1].date}</strong><b>{money(balance)}</b></div>
    </details>
  </section>
}
function CreditTrend({daily,balance,cost}:{daily:typeof creditDays;balance:number;cost:number}){
  const [cursor,inspect]=useState<number|null>(null)
  const last=daily.length
  const ticks=Array.from(new Set([0,.25,.5,.75,1].map(t=>1+Math.round((last-1)*t))))
  const ceiling=Math.max(400,Math.ceil(Math.max(...daily.map(d=>d.cost))/2000)*2000)
  const x=(day:number)=>100*(day-1)/Math.max(1,last-1)
  const y=(value:number)=>100*(1-value/ceiling)
  const points=daily.map((d,i)=>x(i+1)+','+y(d.cost)).join(' ')
  const active=cursor===null?null:daily[cursor-1]
  const focus=active??daily[last-1]
  const position=cursor??last
  const readout=focus.date
  return <>
    <div className="credit-head"><div><strong>{money(balance)}</strong> remaining</div><span>{money(cost)} spent</span></div>
    <div className="credit-chart">
      {[0,.25,.5,.75,1].map(t=><div key={t} className="credit-axis" style={{top:y(t*ceiling)+'%'}}><small>{money(Math.round(t*ceiling)).split('.')[0]}</small></div>)}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="credit-fill" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".25"/><stop offset="1" stopColor="currentColor" stopOpacity=".015"/>
        </linearGradient></defs>
        <polygon points={'0,100 '+points+' '+x(last)+',100'} fill="url(#credit-fill)"/>
        <polyline points={points} stroke="currentColor" fill="none" strokeWidth="2.4" vectorEffect="non-scaling-stroke"/>
      </svg>
      {ticks.map(d=><small className="credit-tick" key={d} style={{left:x(d)+'%'}}>{daily[d-1].date}</small>)}
      <div className="credit-marker" style={{left:x(position)+'%',top:y(focus.cost)+'%'}}/>
      {active&&<div className="credit-tip" style={{left:x(position)+'%',transform:position>last/2?'translateX(-100%)':'none'}}>
        <strong>{readout}</strong>
        <span>Daily spend <b>{money(focus.cost)}</b></span>
      </div>}
      <input type="range" aria-label="Daily spend" min={1} max={last} value={position}
        aria-valuetext={readout+', '+money(focus.cost)+' spent'}
        onFocus={()=>inspect(position)} onBlur={()=>inspect(null)} onChange={e=>inspect(Number(e.target.value))}
        onPointerMove={e=>{const rect=e.currentTarget.getBoundingClientRect();inspect(1+Math.round((last-1)*Math.min(1,Math.max(0,(e.clientX-rect.left)/rect.width))))}}
        onPointerLeave={()=>inspect(null)} onKeyDown={e=>{if(e.key==='Escape')e.currentTarget.blur()}}/>
    </div>
    <div className="credit-key"><span>Daily spend</span></div>
  </>
}
