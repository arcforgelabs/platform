import {defineControlUiPlugin, type ControlUiHost, type ControlUiViewContext, type ControlUiSurfaceProps} from 'openclaw/plugin-sdk/control-ui';
import {PLUGIN_ID, validCapture, promptFor, type Binding, type Review, type Capture, type Note, type Outcome} from './model.ts';
import {renderDocument} from './renderer.ts';
import './control-ui.css';
const updates=new EventTarget();
const key=(b:Binding)=>JSON.stringify([b.agentId,b.sessionKey]);
const el=<K extends keyof HTMLElementTagNameMap>(tag:K,text?:string)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const btn=(text:string,run:(e:MouseEvent)=>void)=>{const b=el('button',text);b.type='button';b.addEventListener('click',e=>{if(e.isTrusted)run(e);});return b;};
export async function request(host:ControlUiHost,binding:Binding,id:string,op:string,payload:Record<string,unknown>={}):Promise<Review>{
  host.signal.throwIfAborted();const result=await host.request<Review>('artifact-review.'+op,{...payload,...binding,id});host.signal.throwIfAborted();if(op!=='get')updates.dispatchEvent(new CustomEvent('review',{detail:{binding,id}}));return result;
}
export async function verifyReview(r:Review,binding:Binding,id:string){
  if(r.id!==id||r.binding.sessionKey!==binding.sessionKey||r.binding.agentId!==binding.agentId)throw new Error('The review belongs to another session.');
  const bytes=new TextEncoder().encode(r.html);const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
  if(hash!==r.revision||bytes.length!==r.bytes)throw new Error('Saved artifact bytes do not match their receipt.');
}
export async function verifyPreview(png:string){
  const header=Uint8Array.from(atob(png.slice(png.indexOf(',')+1, png.indexOf(',')+65)),c=>c.charCodeAt(0));
  const view=new DataView(header.buffer);
  if(view.getUint32(0)!==0x89504e47||view.getUint32(4)!==0x0d0a1a0a)throw new Error('Capture is not a PNG.');
  const w=view.getUint32(16),h=view.getUint32(20);if(!w||!h||w*h>4_000_000||w>4096||h>8192)throw new Error('Capture dimensions exceed the limit.');
  const image=new Image();image.src=png;await image.decode();
  const c=el('canvas');c.width=w;c.height=h;const cx=c.getContext('2d')!;cx.drawImage(image,0,0);const p=cx.getImageData(0,0,w,h).data;
  let different=0;for(let i=4;i<p.length;i+=4)if(Math.abs(p[i]-p[0])+Math.abs(p[i+1]-p[1])+Math.abs(p[i+2]-p[2])+Math.abs(p[i+3]-p[3])>32)different++;
  if(different<16)throw new Error('Capture is blank. Select a region with visible content.');
}
type Staged={review:Review;notes:Note[];text:string};
function mountReview(container:HTMLElement,ctx:ControlUiViewContext<any>,id:string,stage:(s:Staged)=>void){
  const binding:Binding=Object.freeze({agentId:ctx.props.agentId,sessionKey:ctx.props.sessionKey});
  const host=ctx.host;const root=el('section');root.className='ar-review';const status=el('p','Load review…');status.setAttribute('role','status');root.append(status);container.append(root);
  let disposed=false,port:MessagePort|undefined,review:Review|undefined,capture:Capture|undefined,editingId:string|undefined,busy=false,mode='off',group=false,frame:HTMLIFrameElement|undefined,handshakeTimer:ReturnType<typeof setTimeout>|undefined;
  const assert=()=>{ctx.signal.throwIfAborted();host.signal.throwIfAborted();if(disposed)throw new Error('Review view ended.');if(!host.connection.connected||!host.connection.canWrite)throw new Error('This connection cannot save review notes.');};
  const fail=(e:unknown)=>{if(!disposed)status.textContent=e instanceof Error?e.message:'Review failed. Notes remain.';};
  const toolbar=el('div');toolbar.className='ar-toolbar';const body=el('div');body.className='ar-body';const aside=el('div');aside.className='ar-notes';const comment=el('textarea');comment.maxLength=2000;comment.placeholder='Describe the change';comment.setAttribute('aria-label','Review comment');
  const selected=el('p','Inspect is off. Normal document controls work.');const preview=el('img');preview.alt='Selected region preview';preview.hidden=true;
  const notesList=el('div');const receipt=el('p');receipt.className='ar-receipt';
  const recoveryKey='edit:'+key(binding)+':'+id;
  const recover=()=>{const s=host.recoveryStorage;if(!s)throw new Error('Account-bound recovery is unavailable. Reconnect before editing.');s.assertCurrent();return s;};
  const persistEditor=()=>{recover().setItem(recoveryKey,JSON.stringify({comment:comment.value,capture,editingId}));};
  comment.addEventListener('input',()=>{try{persistEditor();}catch(e){fail(e);}});
  const setMode=(next:string)=>{mode=next;port?.postMessage({type:'mode',mode,group});inspect.setAttribute('aria-pressed',String(mode==='inspect'));region.setAttribute('aria-pressed',String(mode==='region'));selected.textContent=mode==='off'?'Inspect is off. Normal document controls work.':'Select targets. Use Up/Down, then Enter in the document. Group adds targets.';};
  const inspect=btn('Inspect',()=>setMode(mode==='inspect'?'off':'inspect'));
  const region=btn('Region',()=>setMode(mode==='region'?'off':'region'));
  const groups=btn('Group',()=>{group=!group;groups.setAttribute('aria-pressed',String(group));setMode(mode);});groups.setAttribute('aria-pressed','false');
  const focus=btn('Focus document',()=>frame?.focus());
  const clear=btn('Stop inspect',()=>{setMode('off');status.textContent='Inspect stopped. Your comment and saved notes remain.';});
  const drawNotes=()=>{
    if(!review)return;
    notesList.replaceChildren(el('h3','Saved notes (shared with session writers)'));
    for(const n of review.notes){const row=el('article');row.append(el('p',n.comment));const a=[...review.attempts].reverse().find(a=>a.noteIds.includes(n.id));row.append(el('small',a?'Handoff: '+a.outcome+' — not proof of chat delivery.':'Unsent'));if(n.capture.png){const img=el('img');img.src=n.capture.png;img.alt='Saved region';row.append(img);}if(!a||a.outcome==='rejected')row.append(btn('Edit note',()=>{if(busy)return;if(comment.value.trim()){status.textContent='Save your current comment before editing another note.';return;}editingId=n.id;capture=structuredClone(n.capture);comment.value=n.comment;preview.hidden=!capture.png;if(capture.png)preview.src=capture.png;try{persistEditor();comment.focus();}catch(e){fail(e);}}));notesList.append(row);}
  };
  const save=btn('Save note',()=>{void (async()=>{
    if(busy)return;assert();if(!review||!capture||!validCapture(capture)||!comment.value.trim())throw new Error('Select targets and add a comment.');
    persistEditor();busy=true;save.disabled=true;comment.readOnly=true;
    const note:Note={id:editingId??crypto.randomUUID(),comment:comment.value.trim(),capture:structuredClone(capture)};
    try{const r=await request(host,binding,id,'save',{version:review.version,notes:[...review.notes.filter(n=>n.id!==note.id),note]});assert();review=r;drawNotes();comment.value='';capture=undefined;editingId=undefined;preview.hidden=true;recover().removeItem(recoveryKey);status.textContent='Note saved. Nothing was sent.';}finally{busy=false;save.disabled=false;comment.readOnly=false;}
  })().catch(fail);});
  const handoff=btn('Prepare chat handoff',()=>{void(async()=>{
    assert();if(!review)throw new Error('Load a review first.');review=await request(host,binding,id,'get');assert();
    const blocked=new Set(review.attempts.filter(a=>a.outcome!=='rejected').flatMap(a=>a.noteIds));const notes=review.notes.filter(n=>!blocked.has(n.id));
    if(!notes.length)throw new Error('No new Unsent notes. Pending or admitted notes cannot be sent again.');
    stage({review,notes,text:promptFor(review,notes)});status.textContent='Prepared, not sent. Select “Review handoff” under Plugins → Advanced → Customize UI → Composer. Load the draft there, then confirm Send. Saved notes remain.';
  })().catch(fail);});
  const reload=btn('Reload saved notes',()=>{void(async()=>{assert();review=await request(host,binding,id,'get');assert();drawNotes();status.textContent='Saved notes reloaded. Your editor remains.';})().catch(fail);});
  toolbar.append(inspect,region,groups,focus,clear);aside.append(selected,preview,comment,save,handoff,reload,notesList);root.append(toolbar,body,receipt);body.append(aside);
  let captureEpoch=0,windowStart=0,messageCount=0;
  void(async()=>{
    review=await request(host,binding,id,'get');await verifyReview(review,binding,id);assert();
    receipt.textContent='Source revision '+review.revision+' · '+review.bytes+' UTF-8 bytes. Static sanitized review, not the original widget.';
    drawNotes();
    const stored=recover().getItem(recoveryKey);if(stored){const d=JSON.parse(stored);if(typeof d.comment==='string'&&d.comment.length<=2000)comment.value=d.comment;if(typeof d.editingId==='string'&&review.notes.some(n=>n.id===d.editingId))editingId=d.editingId;if(validCapture(d.capture)){capture=d.capture;if(capture.png){await verifyPreview(capture.png);preview.src=capture.png;preview.hidden=false;}}}
    assert();frame=el('iframe');frame.title='Isolated artifact review';frame.setAttribute('sandbox','allow-scripts');frame.setAttribute('referrerpolicy','no-referrer');frame.setAttribute('allow',"camera 'none'; microphone 'none'; geolocation 'none'; clipboard-write 'none'");
    frame.srcdoc=renderDocument(review.html);body.prepend(frame);
    frame.addEventListener('load',()=>{
      if(disposed||!frame)return;
      port?.close();const channel=new MessageChannel();port=channel.port1;
      port.onmessage=event=>{
        if(disposed||ctx.signal.aborted)return;
        const now=Date.now();if(now-windowStart>1000){windowStart=now;messageCount=0;}if(++messageCount>30)return;
        const m=event.data;
        if(m?.type==='ready'&&m.v===1){clearTimeout(handshakeTimer);status.textContent='Review ready. Save never sends.';setMode(mode);theme();return;}
        if(m?.type==='error'&&typeof m.message==='string'){status.textContent=m.message.slice(0,240);return;}
        if(!busy&&m?.type==='clear'){++captureEpoch;capture=undefined;preview.hidden=true;selected.textContent='Selection cleared. Your comment remains.';try{persistEditor();}catch(e){fail(e);}return;}
        if(busy||m?.type!=='capture'||!validCapture(m.capture))return;
        const next=structuredClone(m.capture) as Capture;const epoch=++captureEpoch;
        void(async()=>{if(next.png)await verifyPreview(next.png);assert();if(epoch!==captureEpoch)return;capture=next;selected.textContent=next.region?'Region selected. Check the preview before Save.':next.targets.length+' targets: '+next.targets.map(t=>t.label).join(', ');preview.hidden=!next.png;if(next.png)preview.src=next.png;persistEditor();})().catch(fail);
      };
      frame.contentWindow?.postMessage({type:'ar-init',v:1},'*',[channel.port2]);
      handshakeTimer=setTimeout(()=>{if(!disposed)status.textContent='Inspector did not start. Notes remain. Reload the review or check host CSP.';},5000);
    });
  })().catch(fail);
  function theme(){const computed=getComputedStyle(root);const tokens:Record<string,string>={};for(const name of ['--surface','--text','--accent','--card','--muted','--border','--font-body']){const value=computed.getPropertyValue(name).trim();if(value)tokens[name]=value;}if(!tokens['--surface'])tokens['--surface']=computed.getPropertyValue('--bg-content').trim()||computed.getPropertyValue('--bg').trim()||'#ffffff';port?.postMessage({type:'theme',tokens});}
  const onUpdate=(e:Event)=>{const d=(e as CustomEvent).detail;if(d.id===id&&key(d.binding)===key(binding))void request(host,binding,id,'get').then(r=>{if(!disposed){review=r;drawNotes();}}).catch(fail);};
  updates.addEventListener('review',onUpdate);
  const themeObserver=new MutationObserver(()=>theme());themeObserver.observe(document.documentElement,{attributes:true,subtree:true,attributeFilter:['class','style','data-theme','data-theme-mode']});
  const unsubscribe=host.subscribe(()=>{theme();if(!host.connection.connected)status.textContent='Disconnected. Saved notes remain. Reconnect before saving.';});
  return {dispose(){disposed=true;++captureEpoch;clearTimeout(handshakeTimer);unsubscribe();themeObserver.disconnect();updates.removeEventListener('review',onUpdate);port?.close();frame?.remove();root.remove();}};
}
export default defineControlUiPlugin({id:PLUGIN_ID,activate(host){
  const active=new Map<string,string>();const staged=new Map<string,Staged>();const changed=new EventTarget();
  const stage=(s:Staged)=>{staged.set(key(s.review.binding),s);changed.dispatchEvent(new Event('change'));};
  host.ui.registerInlineView({id:'review',version:1,mount(container,ctx){
    const payload=ctx.props.payload as {id?:string};if(!payload||typeof payload.id!=='string'||!/^[a-f0-9]{64}$/.test(payload.id))throw new Error('Invalid review reference.');
    const id=payload.id;const open=btn('Open Artifact Review',()=>{active.set(key(ctx.props as Binding),id);ctx.host.ui.openPanel('review',{sessionKey:ctx.props.sessionKey,agentId:ctx.props.agentId});});container.append(open);
    return {dispose:()=>open.remove()};
  }});
  host.ui.registerPanel({id:'review',label:'Artifact Review',icon:'scan',mount(container,ctx){const id=active.get(key(ctx.props as Binding));if(!id){const p=el('p','Open a saved Artifact Review from its chat result. Earlier revisions and notes remain separate.');container.append(p);return {dispose:()=>p.remove()};}return mountReview(container,ctx,id,stage);}});
  host.ui.registerReplacement({id:'review-handoff',label:'Review handoff',surface:'composer',mount(container,initial){
    let ctx=initial,disposed=false,busy=false,loaded:{s:Staged;requestId:string;r:Review}|undefined;
    const root=el('section');root.className='ar-review';const info=el('p','Prepare notes in Artifact Review first.');info.setAttribute('role','status');const normal=el('div');const disposeDefault=ctx.mountDefault(normal);
    const binding=()=>({sessionKey:ctx.props.sessionKey!,agentId:ctx.props.agentId});
    const current=()=>{ctx.signal.throwIfAborted();if(disposed||!ctx.presented||!ctx.host.connection.connected||!ctx.host.connection.canWrite)throw new Error('Composer is unavailable. Notes remain.');};
    const update=()=>{const s=staged.get(key(binding()));load.disabled=!s||busy||!!loaded;send.disabled=!loaded||busy||ctx.props.sending||!ctx.props.canSend||ctx.props.draft!==loaded.s.text;if(s&&!loaded&&!busy)info.textContent='Notes prepared. Load draft records a pending handoff before staging. It does not send.';};
    const load=btn('Load review draft',()=>{void(async()=>{
      if(busy||loaded)return;current();const s=staged.get(key(binding()));if(!s)throw new Error('No prepared notes.');if(ctx.props.draft.trim())throw new Error('Keep your current draft first. This will not overwrite it.');
      const b=Object.freeze({...binding()}),requestId=crypto.randomUUID();busy=true;update();
      try{
        // Fence BEFORE setDraft: the default composer or a later replacement may also send.
        // Those paths have no SDK receipt callback and therefore remain pending/unknown.
        const r=await request(ctx.host,b,s.review.id,'begin',{version:s.review.version,requestId,noteIds:s.notes.map(n=>n.id)});current();
        if(key(binding())!==key(b)||ctx.props.draft.trim())throw new Error('Composer changed. Notes remain pending; do not resend.');
        loaded={s,requestId,r};staged.delete(key(b));ctx.props.setDraft(s.text);
        info.textContent='Draft staged, not sent. Confirm review send records chat admission only. Other send paths remain unknown.';
      }catch(e){staged.delete(key(b));throw e;}finally{busy=false;update();}
    })().catch(e=>{info.textContent=(e as Error).message+' Notes remain.';});});
    const cancel=btn('Cancel handoff',()=>{if(busy)return;if(loaded&&ctx.props.draft===loaded.s.text)ctx.props.setDraft('');const wasLoaded=!!loaded;loaded=undefined;staged.delete(key(binding()));info.textContent=wasLoaded?'Cancelled. Saved notes remain. The staged handoff stays pending because other send paths cannot be ruled out. Check chat; do not resend.':'Cancelled. Saved notes remain Unsent.';update();});
    const send=btn('Confirm review send',()=>{void(async()=>{
      if(busy||!loaded)return;current();if(!ctx.props.canSend||ctx.props.sending||ctx.props.draft!==loaded.s.text)throw new Error('The draft changed or chat cannot send. Notes remain.');
      const {s,requestId,r}=loaded,b=Object.freeze({...binding()});if(key(b)!==key(s.review.binding))throw new Error('Session changed. Notes remain.');busy=true;update();
      let outcome:Outcome='unknown';try{const result=await ctx.props.send();outcome=result===true?'admitted':result===false?'rejected':'unknown';}catch{outcome='unknown';}
      loaded=undefined;
      try{await request(ctx.host,b,r.id,'outcome',{version:r.version,requestId,outcome});
        if(!disposed)info.textContent=outcome==='admitted'?'Chat admitted the handoff. Delivery is not verified. Notes remain.':outcome==='rejected'?'Chat rejected the handoff. Notes remain. Reload notes before a new attempt.':'Outcome unknown. Check chat. Do not resend. Notes remain.';
      }catch(e){if(!disposed)info.textContent='Outcome could not be saved. Check chat. Do not resend. Notes remain pending.';}
      finally{busy=false;if(!disposed)update();}
    })().catch(e=>{info.textContent=(e as Error).message;});});
    root.append(info,load,send,cancel,normal);container.append(root);changed.addEventListener('change',update);update();
    return {update(next){ctx=next;update();},dispose(){disposed=true;changed.removeEventListener('change',update);disposeDefault();root.remove();}};
  }});
}});
