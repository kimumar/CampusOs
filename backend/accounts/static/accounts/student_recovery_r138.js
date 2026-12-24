/* M8 v3 metadata, browser-local encrypted recovery. No polling, raw files,
   private service worker, inference, or automatic upload. */
(function(root){
'use strict';
const MAX_ROWS=400, MAX_PLAIN=1024*1024, MAX_FILE=2*1024*1024;
const KINDS={course:['id','code','title','units','created_at','updated_at','is_deleted'],lecture:['id','course_id','manual_course_code','manual_course_title','day','start_minute','end_minute','venue','lecturer','created_at','updated_at','is_deleted'],task:['id','title','kind','due_at','course_id','course_name','course_code','done','completed_at','created_at','updated_at','is_deleted']};
const encoder=new TextEncoder(), decoder=new TextDecoder('utf-8',{fatal:true});
const fail=(m)=>{throw new Error(m);};
const key=(r)=>JSON.stringify([r.kind,r.id]);
const object=(v)=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const fields=(v,ks)=>object(v)&&Object.keys(v).every(k=>ks.includes(k));
const identity=(kind,id)=>Object.hasOwn(KINDS,kind)&&typeof id==='string'&&id.length>0&&id.length<=100&&!/[\x00\r\n]/.test(id);
const hex=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const revision=v=>Number.isSafeInteger(v)&&v>=0;
function payload(kind,id,v,deleted){
 if(!identity(kind,id)||!fields(v,KINDS[kind])||v.id!==id||typeof deleted!=='boolean'||v.is_deleted!==deleted)fail('Invalid metadata fields');
 // Strictly primitive allowlisted data; server validates semantic rules.
 for(const x of Object.values(v))if(!(['string','boolean','number'].includes(typeof x))||(typeof x==='string'&&(x.length>240||/^(data:|%PDF-)/i.test(x)))||(typeof x==='number'&&!Number.isSafeInteger(x)))fail('Invalid metadata value');
 if(typeof v.updated_at!=='string'||!Number.isFinite(Date.parse(v.updated_at)))fail('Invalid timestamp');
 if(deleted&&Object.keys(v).some(k=>!['id','updated_at','is_deleted'].includes(k)))fail('Invalid tombstone');
 return v;
}
function row(r){
 if(!fields(r,['kind','id','revision','digest','deleted','payload','state'])||!identity(r.kind,r.id)||!revision(r.revision)||r.revision===0||!hex(r.digest))fail('Unverifiable metadata; review required');
 payload(r.kind,r.id,r.payload,r.deleted);
 return {kind:r.kind,id:r.id,revision:r.revision,digest:r.digest,deleted:r.deleted,payload:r.payload};
}
function change(c){
 if(!fields(c,['kind','id','expected_revision','expected_digest','deleted','payload'])||!identity(c.kind,c.id)||!revision(c.expected_revision)||(c.expected_revision===0?c.expected_digest!==null:!hex(c.expected_digest)))fail('Invalid change');
 payload(c.kind,c.id,c.payload,c.deleted);return c;
}
function size(v){return encoder.encode(JSON.stringify(v)).length;}
function snapshot(v,owner){
 if(!fields(v,['format','account','records','pending','cursor'])||v.format!=='cw-browser-metadata-v3'||v.account!==owner||!Array.isArray(v.records)||!Array.isArray(v.pending)||v.records.length>MAX_ROWS||v.pending.length>40||!(v.cursor===null||(typeof v.cursor==='string'&&v.cursor.length<=4096)))fail('Invalid or different-account backup');
 const records=v.records.map(row),pending=v.pending.map(change);
 for(const list of [records,pending])if(new Set(list.map(key)).size!==list.length)fail('Duplicate metadata');
 if(size(v)>MAX_PLAIN)fail('Storage limit reached; use downloaded backup and review');
 return {format:v.format,account:owner,records,pending,cursor:v.cursor};
}
function mergeRows(old,incoming){
 const map=new Map(old.map(r=>[key(r),row(r)]));
 for(const x of incoming){const n=row(x),o=map.get(key(n));if(o&&(n.revision<o.revision||(n.revision===o.revision&&(n.digest!==o.digest||n.deleted!==o.deleted))||(o.deleted&&!n.deleted)))fail('Revision history conflict; preserve backup and review');map.set(key(n),n);}
 if(map.size>MAX_ROWS)fail('Browser storage limit reached; use native recovery for larger histories');return [...map.values()];
}
function canonical(v){return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+JSON.stringify(v[k]).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'))).join(',')+'}';}
async function validateDigests(records,crypto){for(const r of records){row(r);const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',encoder.encode(canonical(r.payload)))),b=>b.toString(16).padStart(2,'0')).join('');if(digest!==r.digest)fail('Metadata payload digest mismatch; review required');}}
function witness(r){return [r.kind,r.id,r.revision,r.digest,r.deleted];}
function stage(r,p){const deleted=p.is_deleted===true;payload(r.kind,r.id,p,deleted);if(r.deleted&&!deleted)fail('A deleted identity cannot be restored');return change({kind:r.kind,id:r.id,expected_revision:r.revision,expected_digest:r.digest,deleted,payload:p});}
function mergeBackup(current,backup){
 // Never promote imported rows or drafts into server writes automatically.
 const known=new Map(current.records.map(r=>[key(r),r]));
 const review=backup.records.map(r=>({record:r,current:known.get(key(r))||null}));
 return {review,pending:backup.pending};
}
function b64(a){let s='';for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode(...a.subarray(i,i+8192));return btoa(s);}
function un64(s){if(typeof s!=='string'||s.length>MAX_FILE||!/^([A-Za-z0-9+/]{4})*([A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(s))fail('Invalid backup envelope');return Uint8Array.from(atob(s),c=>c.charCodeAt(0));}
async function derive(password,salt,crypto){if(typeof password!=='string'||password.length<12||password.length>256)fail('Use a 12–256 character passphrase');const material=await crypto.subtle.importKey('raw',encoder.encode(password),'PBKDF2',false,['deriveKey']);return crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt,iterations:600000},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);}
const aad=encoder.encode('CampusWalkManualBackup/1');
async function seal(v,password,crypto){await validateDigests(v.records,crypto);const plain=encoder.encode(JSON.stringify(snapshot(v,v.account)));const salt=crypto.getRandomValues(new Uint8Array(16)),nonce=crypto.getRandomValues(new Uint8Array(12));const all=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv:nonce,additionalData:aad,tagLength:128},await derive(password,salt,crypto),plain));return JSON.stringify({version:1,salt:b64(salt),nonce:b64(nonce),cipher:b64(all.slice(0,-16)),tag:b64(all.slice(-16))});}
async function open(text,password,owner,crypto){if(typeof text!=='string'||text.length>MAX_FILE)fail('Backup too large');const e=JSON.parse(text);if(!fields(e,['version','salt','nonce','cipher','tag'])||e.version!==1)fail('Unsupported backup');const salt=un64(e.salt),nonce=un64(e.nonce),cipher=un64(e.cipher),tag=un64(e.tag);if(salt.length!==16||nonce.length!==12||tag.length!==16||cipher.length>MAX_PLAIN)fail('Invalid backup envelope');const all=new Uint8Array(cipher.length+16);all.set(cipher);all.set(tag,cipher.length);const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:nonce,additionalData:aad,tagLength:128},await derive(password,salt,crypto),all);const v=snapshot(JSON.parse(decoder.decode(plain)),owner);await validateDigests(v.records,crypto);return v;}
const api={canonical,validateDigests,snapshot,mergeRows,mergeBackup,stage,witness,seal,open,row,change,key,MAX_ROWS,MAX_FILE};
if(typeof module!=='undefined'&&module.exports){module.exports=api;return;}
const doc=root.document, panel=doc.getElementById('cw-recovery');if(!panel)return;
const $=id=>doc.getElementById('cw-recovery-'+id),owner=panel.dataset.owner,marker=panel.dataset.marker,endpoint=panel.dataset.endpoint,storageKey='cw.recovery.r138.'+panel.dataset.scope;
let data={format:'cw-browser-metadata-v3',account:owner,records:[],pending:[],cursor:null},imported=null,selected=null,busy=false,epoch=0,invalid=false;
const status=m=>{if(panel.isConnected)$('status').textContent=m;};
const clear=()=>{epoch++;invalid=true;data={format:'cw-browser-metadata-v3',account:owner,records:[],pending:[],cursor:null};imported=null;selected=null;if(panel.isConnected){$('password').value='';$('payload').value='';$('file').value='';$('rows').replaceChildren();$('edit').hidden=true;}};
function active(n){if(invalid||epoch!==n||!panel.isConnected||doc.visibilityState!=='visible'||!navigator.onLine)fail('Account or page changed. Reload to continue.');}
function check(n){active(n);if(!$('consent').checked)fail('Confirm explicit consent first.');}
async function request(action,body,n){check(n);const res=await fetch(endpoint,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'manual',headers:{'Content-Type':'application/json','X-CSRFToken':doc.querySelector('#cw-recovery-csrf input').value,'X-CW-Account':marker},body:JSON.stringify({action,metadata_version:3,consent:true,...body})});active(n);if(res.status===403||res.status===401||res.type==='opaqueredirect'||res.status===302){try{localStorage.removeItem(storageKey);}catch(_){}clear();fail('Account access revoked. Sign in again.');}const result=await res.json();active(n);if(!res.ok)fail(result.detail||'Sync unavailable. Retry later.');return result;}
async function verify(records,n){await validateDigests(records,root.crypto);active(n);for(let i=0;i<records.length;i+=40){const batch=records.slice(i,i+40).map(witness);const result=await request('verify',{witnesses:batch},n);if(result.verified!==batch.length||result.version!==3)fail('Invalid verification result');}}
async function pull(n){await verify(data.records,n);const result=await request('pull',{cursor:data.cursor},n);if(result.version!==3||!Array.isArray(result.records)||result.records.length>40||typeof result.cursor!=='string'||typeof result.more!=='boolean')fail('Invalid delta');await validateDigests(result.records,root.crypto);active(n);data=snapshot({...data,records:mergeRows(data.records,result.records),cursor:result.cursor},owner);render();status(result.more?'Page received. Select Pull again for more records.':'Current delta received.');}
function text(tag,value){const e=doc.createElement(tag);e.textContent=value;return e;}
function render(){const target=$('rows');target.replaceChildren();target.appendChild(text('h2',`${data.records.length} local metadata records · ${data.pending.length} staged`));for(const c of data.pending){const e=text('article','');e.className='job';e.appendChild(text('p','Staged: '+c.kind+' '+c.id+' · base revision '+c.expected_revision));e.appendChild(text('pre',JSON.stringify(c.payload,null,2)));target.appendChild(e);}for(const r of data.records){const item=text('article','');item.className='job';item.appendChild(text('p',`${r.kind} · ${r.deleted?'Deleted':r.payload.title||r.payload.code||r.id} · revision ${r.revision}`));if(!r.deleted&&panel.dataset.manual!=='1'){const b=text('button','Review change');b.type='button';b.onclick=()=>{selected=r;$('payload').value=JSON.stringify(r.payload,null,2);$('edit').hidden=false;};item.appendChild(b);}target.appendChild(item);}if(imported){target.appendChild(text('h2','Imported backup — review only'));for(const x of mergeBackup(data,imported).review){const r=x.record;const e=text('article','');e.className='job';e.appendChild(text('p',`${r.kind} ${r.id}: backup revision ${r.revision}; ${x.current?'local revision '+x.current.revision:'not in current local view'}`));e.appendChild(text('pre',JSON.stringify(r.payload,null,2)));target.appendChild(e);}if(imported.pending.length){target.appendChild(text('h3','Imported drafts — not automatically applied'));for(const c of imported.pending)target.appendChild(text('pre',JSON.stringify(c,null,2)));}}}
function bind(id,fn){$(id).addEventListener('click',async()=>{if(busy||invalid)return;busy=true;const n=epoch;try{check(n);await fn(n);active(n);}catch(e){status(e.message||'Operation failed.');}finally{busy=false;}});}
bind('pull',pull);bind('reset',async n=>{if(data.pending.length)fail('Export pending changes before restarting; clear staged changes explicitly first.');data=snapshot({...data,cursor:null,records:[]},owner);await pull(n);});
bind('stage',async()=>{if(!selected||panel.dataset.manual==='1')fail('Changes unavailable');const payload=JSON.parse($('payload').value);payload.updated_at=new Date().toISOString();const c=stage(selected,payload);data=snapshot({...data,pending:[...data.pending.filter(x=>key(x)!==key(c)),c]},owner);selected=null;$('payload').value='';$('edit').hidden=true;render();status('Change staged, not uploaded.');});
bind('push',async n=>{if(panel.dataset.manual==='1')fail('Manual backup only');if(!data.pending.length)fail('No staged changes');const batch=data.pending.slice();const result=await request('push',{changes:batch},n);if(result.version!==3||!Array.isArray(result.results)||result.results.length!==batch.length)fail('Invalid acknowledgement');let records=data.records.slice(),pending=[];for(let i=0;i<batch.length;i++){const r=result.results[i],c=batch[i];if(key(r)!==key(c))fail('Mismatched acknowledgement');if(r.state==='accepted'){await validateDigests([r],root.crypto);active(n);records=mergeRows(records,[r]);}else if(r.state==='conflict'){pending.push(c);if(r.revision>0&&!r.review_required){await validateDigests([r],root.crypto);active(n);records=mergeRows(records,[r]);}}else fail('Unknown acknowledgement');}data=snapshot({...data,records,pending},owner);render();status(pending.length?'Conflicts retained. Export/review before editing again.':'Changes accepted.');});
async function statusCheck(n){const r=await request('status',{},n);if(r.authorized!==true||r.version!==3)fail('Access verification failed');}
bind('discard',async()=>{data={...data,pending:[]};render();status('Staged changes discarded, no server changes.');});
bind('restore',async n=>{if(!imported)fail('Open a saved or downloaded copy first');await statusCheck(n);await verify(imported.records,n);active(n);const records=mergeRows(data.records,imported.records.filter(r=>!data.records.some(o=>key(o)===key(r)&&o.revision>r.revision)));const pending=data.pending.slice();for(const c of imported.pending){if(pending.some(o=>key(o)===key(c)))fail('Existing staged change conflicts; review/export first');pending.push(c);}data=snapshot({...data,records,pending,cursor:null},owner);imported=null;render();status('Verified backup restored locally. Staged changes require separate confirmation.');});
bind('store',async n=>{await statusCheck(n);const enc=await seal(data,$('password').value,root.crypto);active(n);localStorage.setItem(storageKey,enc);$('password').value='';status('Encrypted browser copy saved. Keep a downloaded backup too.');});
bind('load',async n=>{await statusCheck(n);const enc=localStorage.getItem(storageKey);if(!enc)fail('No saved copy; browser storage may have been cleared.');const v=await open(enc,$('password').value,owner,root.crypto);active(n);imported=v;$('password').value='';render();status('Saved copy decrypted for review; select Restore verified copy to check server history. No automatic upload.');});
bind('export',async n=>{await statusCheck(n);const enc=await seal(data,$('password').value,root.crypto);active(n);const url=URL.createObjectURL(new Blob([enc],{type:'application/json'}));const a=doc.createElement('a');a.href=url;a.download='CampusWalk-metadata.cwbackup';a.click();URL.revokeObjectURL(url);$('password').value='';status('Encrypted backup prepared.');});
bind('import',async n=>{await statusCheck(n);const f=$('file').files[0];if(!f||f.size>MAX_FILE)fail('Select a bounded encrypted backup');const v=await open(await f.text(),$('password').value,owner,root.crypto);active(n);imported=v;$('password').value='';$('file').value='';render();status('Backup opened for review. No automatic upload.');});
bind('clear',async()=>{localStorage.removeItem(storageKey);status('Encrypted browser copy cleared.');});
root.addEventListener('cw-private-invalidated',clear);root.addEventListener('pagehide',clear);root.addEventListener('offline',clear);doc.addEventListener('visibilitychange',()=>{if(doc.visibilityState!=='visible')clear();});
render();
})(typeof window==='undefined'?globalThis:window);
