import {useState, useEffect, type ReactNode} from 'react'
import {useMe} from '@/lib/api'
import {ArrowLeft, ChevronRight, Fingerprint, KeyRound, Laptop, Smartphone} from 'lucide-react'
import {Dialog, DialogContent, DialogTitle, DialogDescription} from '@/components/ui/dialog'

export function SettingsSecurity(){
  const me=useMe()
  if(me.isPending)return null
  return me.data?.email==='owner@example.test' && me.data.accounts?.[0]?.id==='c7k2mq'?<SecurityPreview/>:<LiveSecurity/>
}

import {previewHosts} from 'arc-preview-build-card'
const securityViews={
  home:['Security and login','Manage your sign-in methods, linked accounts and active sessions.'],
  sessions:['Active sessions','Review where you’re signed in and log out of devices you no longer use.'],
  passkeys:['Passkeys','Use your fingerprint, face or device PIN to sign in without a password.'],
  keys:['Hardware security keys','Use a physical security key as a second step after your password.'],
  linked:['Linked accounts','Connect Google or GitHub to sign in to Arc Forge.'],
  recovery:['Recovery codes','Keep these single-use codes somewhere safe in case you lose your second sign-in method.'],
  support:['Support access','SSH access lasts up to seven days and covers every agent on the computer.']
}
type SecurityView=keyof typeof securityViews
const sessionExamples=[
  ['Chrome on Windows','192.0.2.15 · Current browser'],
  ['Safari on iPhone','198.51.100.28 · Last used 19 Dec 2026 at 5:27 pm'],
  ['Safari on macOS','203.0.113.7 · Last used 18 Dec 2026 at 8:23 pm'],
  ['Firefox on Linux','192.0.2.34 · Last used 16 Dec 2026 at 3:33 pm']
]
function SecurityRow({title,detail,value,go,icon}:{title:string;detail?:string;value?:ReactNode;go?:()=>void;icon?:ReactNode}){
  const content=<>{icon}<span className="sec-copy"><strong>{title}</strong>{detail&&<small>{detail}</small>}</span>{value}{go&&<ChevronRight size={16}/>}</>
  return go?<button className="sec-row" onClick={go}>{content}</button>:<div className="sec-row">{content}</div>
}
function SecurityPreview(){
  const navigate=route.useNavigate()
  const requested=route.useSearch().view
  const view=requested&&Object.hasOwn(securityViews,requested)?requested as SecurityView:'home'
  const show=(next:SecurityView)=>navigate({search:next==='home'?{}:{view:next}})
  const [sessions,setSessions]=useState(sessionExamples)
  const [keys,setKeys]=useState({passkeys:['Windows Hello','iCloud Keychain'],keys:['USB security key']})
  const [linked,setLinked]=useState(['Google'])
  const [otp,setOtp]=useState(true)
  const [password,setPassword]=useState('Last changed 1 Dec 2026')
  const [codes,setCodes]=useState('Created 1 Dec 2026')
  const [support,setSupport]=useState<string[]>([])
  const [action,ask]=useState<{title:string;label:string;run:()=>void;danger:boolean}|null>(null)
  const confirm=(title:string,label:string,run:()=>void,danger=false)=>ask({title,label,run,danger})
  const pill=(label:string,click:()=>void,danger=false)=><button className="sec-pill" data-danger={danger} onClick={click}>{label}</button>
  const [title,detail]=securityViews[view]
  useEffect(()=>{document.getElementById('security-heading')?.scrollIntoView({block:'start'})},[view])
  return <div className="sec-page" data-view={view}>
    <div id="security-heading">{view!=='home'&&<button className="sec-back" onClick={()=>show('home')}><ArrowLeft size={15}/>Back</button>}
      <header><h1>{title}</h1><span>Preview</span></header>
      <p>{detail}</p>
    </div>
    {view==='home'&&<>
      <h2>How you log in</h2>
      <SecurityRow title="Passkeys" detail={securityViews.passkeys[1]} value={keys.passkeys.length} go={()=>show('passkeys')}/>
      <SecurityRow title="Password" detail={password} value={pill('Change',()=>confirm('Change password?','Change',()=>setPassword('Changed just now')))}/>
      <SecurityRow title="Linked accounts" detail={securityViews.linked[1]} value={linked.length} go={()=>show('linked')}/>
      <h2>Multi-factor authentication (MFA)</h2>
      <SecurityRow title="Authenticator app" detail={otp?'Use one-time codes from your authenticator app.':'Set up an app to generate one-time codes.'} value={pill(otp?'Remove':'Set up',()=>confirm(otp?'Remove authenticator app?':'Set up authenticator app?',otp?'Remove':'Set up',()=>setOtp(!otp),otp))}/>
      <SecurityRow title="Hardware security keys" detail={securityViews.keys[1]} value={keys.keys.length} go={()=>show('keys')}/>
      <SecurityRow title="Recovery codes" detail="Use a single-use code if you lose access to your app or security key." value={codes?'Manage':'Set up'} go={()=>show('recovery')}/>
      <h2>Sessions</h2>
      <SecurityRow title="Active sessions" detail={securityViews.sessions[1]} value={sessions.length} go={()=>show('sessions')}/>
      <h2>Support access</h2>
      <SecurityRow title="Temporary SSH access" detail={securityViews.support[1]} value="Manage" go={()=>show('support')}/>
    </>}
    {view==='sessions'&&sessions.map((s,i)=><SecurityRow key={s[1]} icon={s[0].includes('iPhone')?<Smartphone/>:<Laptop/>} title={s[0]} detail={s[1]} value={i===0?<span className="sec-state">Current session</span>:pill('Log out',()=>confirm('Log out of '+s[0]+'?', 'Log out',()=>setSessions(sessions.filter(row=>row!==s)),true))}/>)}
    {(view==='passkeys'||view==='keys')&&<>
      {keys[view].map(key=><SecurityRow key={key} title={key} icon={view==='keys'?<KeyRound/>:<Fingerprint/>} value={pill('Remove',()=>confirm('Remove '+key+'?', 'Remove',()=>setKeys({...keys,[view]:keys[view].filter(k=>k!==key)}),true))}/>)}
      <div className="mt-4">{pill(view==='keys'?'Add security key':'Add passkey',()=>confirm(view==='keys'?'Add a sample security key?':'Add a sample passkey?','Add',()=>{
        const prefix=view==='keys'?'Security key ':'Passkey '
        let n=1
        while(keys[view].includes(prefix+n))n++
        setKeys({...keys,[view]:[...keys[view],prefix+n]})
      }))}</div>
    </>}
    {view==='linked'&&['Google','GitHub'].map(provider=>{
      const connected=linked.includes(provider)
      const verb=connected?'Unlink':'Link'
      return <SecurityRow key={provider} title={provider} detail={connected?'Linked':'Not linked'} value={pill(verb,()=>confirm(verb+' '+provider+'?',verb,()=>setLinked(connected?linked.filter(p=>p!==provider):[...linked,provider]),connected))}/>
    })}
    {view==='recovery'&&<>
      <SecurityRow title="Recovery codes" detail={codes||'Not set up'} value={pill(codes?'New codes':'Set up',()=>confirm(codes?'Replace existing recovery codes?':'Set up recovery codes?',codes?'Replace':'Set up',()=>setCodes('Created just now')))}/>
      {codes&&<SecurityRow title="Remove recovery codes" detail="Existing codes will stop working." value={pill('Remove',()=>confirm('Remove recovery codes?','Remove',()=>setCodes(''),true),true)}/>}
    </>}
    {view==='support'&&previewHosts.map(({gatewayId:name,members})=>{
      const enabled=support.includes(name)
      return <SecurityRow key={name} title={name} detail={members.map(a=>a.name).join(', ')+' · '+(enabled?'Support access enabled for 7 days':'No support access')} value={pill(enabled?'End access':'Allow',()=>confirm(enabled?'End access to '+name+'?':'Allow access to '+name+' for 7 days?',enabled?'End access':'Allow',()=>setSupport(enabled?support.filter(n=>n!==name):[...support,name]),enabled))}/>
    })}
    <Dialog open={!!action} onOpenChange={v=>{if(!v)ask(null)}}>{action&&<DialogContent>
      <DialogTitle>{action.title}</DialogTitle><DialogDescription>This preview uses sample data. Your account and devices won’t change.</DialogDescription>
      <div className="flex justify-end gap-2"><Button variant="outline" onClick={()=>ask(null)}>Cancel</Button><Button variant={action.danger?'destructive':'default'} onClick={()=>{action.run();ask(null)}}>{action.label}</Button></div>
    </DialogContent>}</Dialog>
  </div>
}
