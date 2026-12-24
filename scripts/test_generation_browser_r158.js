'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),{webcrypto}=require('node:crypto');
class Element{
 constructor(){this.events={};this.value='';this.checked=false;this.disabled=false;this.textContent='';this.children=[];this.isConnected=true;}
 addEventListener(name,fn){(this.events[name]??=[]).push(fn);}
 async emit(name){for(const fn of this.events[name]??[])await fn({preventDefault(){}});}
 replaceChildren(){this.children=[];}
 append(...nodes){this.children.push(...nodes);}
}
(async()=>{
 const ids={};const get=id=>ids[id]??=new Element();const doc=new Element();doc.getElementById=get;doc.createElement=()=>new Element();doc.visibilityState='visible';const win=new Element();win.CWStudyReuseM35B=require('../backend/accounts/static/accounts/study_reuse_m35b.js');let accesses=0,requests=0,blocked=false,wrong=false,wait=null,seen;
 win.cwCheckStudyAccessR155=async()=>{accesses++;if(blocked)throw Error('restricted');};
 const root=get('cw-generation-r158');root.dataset={endpoint:'/app/academic/assistant/?origin=assistant',marker:'a'};const form=get('cw-generation-form'),submit=new Element(),csrf=new Element();csrf.value='csrf';form.querySelector=s=>s.includes('csrf')?csrf:submit;
 const excerpt=get('cw-generation-excerpt'),question=get('cw-generation-question'),mode=get('cw-generation-mode'),consent=get('cw-generation-consent'),result=get('cw-generation-result');mode.value='explain';
 const draft={generated:true,verified:false,answer:'<script>not markup</script>',evidence:'source text',practice_question:'Check understanding',source_sha256:Buffer.from(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode('source text'))).toString('hex')};
 let responseStatus=200,eligible=true,general=false,reuseMode=false;const token=`m35b1.${Math.floor(Date.now()/1000)+300}.a.b.${'a'.repeat(64)}.${'b'.repeat(64)}`;const fetch=async(url,opts)=>{if(url.includes('status=1'))return {ok:true,json:async()=>({eligible})};requests++;seen=opts;if(wait)await wait;return {ok:responseStatus===200,status:responseStatus,json:async()=>responseStatus===200?(general?(reuseMode&&JSON.parse(opts.body).reuse_receipt?{reuse_approved:true,reuse_receipt:token}:{...draft,evidence:'',source_kind:'general_knowledge',source_sha256:null,...(reuseMode?{reuse_receipt:token}:{})}):{...draft,source_sha256:wrong?'bad':draft.source_sha256}):({detail:'synthetic response'})};};
 const ctx={document:doc,window:win,navigator:{onLine:true},fetch,AbortController,crypto:webcrypto,TextEncoder,Uint8Array};vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../backend/accounts/static/accounts/generation_r158.js'),'utf8'),ctx);
 const fill=()=>{excerpt.value='source text';question.value='question';consent.checked=true;};
 fill();consent.checked=false;await form.emit('submit');assert.equal(requests,0);
 fill();blocked=true;await form.emit('submit');assert.equal(requests,0);blocked=false;
 fill();await form.emit('submit');assert.equal(requests,1);assert.equal(seen.headers['X-CW-Account-Marker'],'a');assert.match(seen.headers['Idempotency-Key'],/^[0-9a-f-]{36}$/);assert.equal(seen.cache,'no-store');assert.equal(result.children[1].textContent,draft.answer);assert.equal(result.children.length,6);const firstKey=seen.headers['Idempotency-Key'];
 eligible=false;fill();await form.emit('submit');assert.equal(result.children.length,0);eligible=true;general=true;fill();excerpt.value='';await form.emit('submit');assert.equal(result.children[1].textContent,draft.answer);general=false;
 reuseMode=true;general=true;fill();excerpt.value='';question.value='Explain photosynthesis';await form.emit('submit');assert.equal(JSON.parse(seen.body).reuse_receipt,undefined);const originalReuseKey=seen.headers['Idempotency-Key'];consent.checked=true;await form.emit('submit');assert.equal(JSON.parse(seen.body).reuse_receipt,undefined);assert.notEqual(seen.headers['Idempotency-Key'],originalReuseKey);assert.equal(result.children[1].textContent,draft.answer);assert.ok(!seen.body.includes(draft.answer));reuseMode=false;general=false;
 // A failed transport retry reuses the same key; a successful new submission gets a fresh key.
 result.replaceChildren();responseStatus=503;fill();await form.emit('submit');const retryKey=seen.headers['Idempotency-Key'];assert.notEqual(retryKey,firstKey);responseStatus=200;fill();await form.emit('submit');assert.equal(seen.headers['Idempotency-Key'],retryKey);
 // A replay response invalidates the key so a deliberate new submission can be counted separately.
 responseStatus=409;fill();await form.emit('submit');const replayKey=seen.headers['Idempotency-Key'];responseStatus=200;fill();await form.emit('submit');assert.notEqual(seen.headers['Idempotency-Key'],replayKey);
 await win.emit('cw-private-invalidated');assert.equal(result.children.length,0);assert.equal(excerpt.value,'');assert.equal(consent.checked,false);
 fill();wrong=true;await form.emit('submit');assert.equal(result.children.length,0);wrong=false;
 let release;wait=new Promise(r=>release=r);fill();const pending=form.emit('submit');await new Promise(r=>setImmediate(r));excerpt.value='changed';await excerpt.emit('input');assert.equal(seen.signal.aborted,true);release();await pending;assert.equal(result.children.length,0);assert.equal(excerpt.value,'changed');assert.equal(submit.disabled,false);
 wait=null;fill();await form.emit('submit');doc.visibilityState='hidden';await doc.emit('visibilitychange');assert.equal(result.children.length,0);assert.equal(question.value,'');assert.ok(accesses>=6);console.log('Browser lifecycle: consent, access denial, headers, safe rendering, source hash, invalidation, abort, visibility passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
