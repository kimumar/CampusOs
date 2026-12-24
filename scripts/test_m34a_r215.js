'use strict';
const assert=require('node:assert/strict'), {webcrypto:c}=require('node:crypto'),fs=require('node:fs'),vm=require('node:vm');
const v=require('../backend/accounts/static/accounts/study_material_r143.js');
const scope='a'.repeat(64),id='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',id2='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',id3='cccccccc-cccc-cccc-cccc-cccccccccccc';
const note=(id,text)=>({id,title:'Study',text,updated:1}),empty={version:1,scope,notes:[]};
(async()=>{
 let old={...empty,notes:[note(id,'Old deleted'),note(id2,'Keep')]};let current=v.deleteNote(old,id);assert.deepEqual(current.deleted_notes,[id]);assert.equal(v.restoreNotes(current,old).notes.length,1);
 assert.equal(v.restoreNotes(current,{...empty,notes:[note(id3,'New')]}).notes.length,2);
 assert.throws(()=>v.restoreNotes(current,{...empty,notes:[note(id2,'Conflict')]}),/differs/);
 assert.throws(()=>v.restoreNotes(current,{...empty,deleted_notes:[id2]}),/conflicts/);
 assert.throws(()=>v.validate({...old,deleted_notes:[id]},scope));assert.throws(()=>v.validate({...empty,deleted_notes:Array(4097).fill(id)},scope));
 assert.throws(()=>v.restoreNotes(current,{...empty,scope:'b'.repeat(64)}));
 const original=new TextEncoder().encode('%PDF-1.4\nsynthetic');current=v.addDocument(current,id3,'Lecture.pdf',original);current=v.classifyDocument(current,id3,1,true,'PHY101');current=v.prepareDocument(current,id3,2,'Momentum is conserved.');
 const backup=v.notesOnly(current);assert(!JSON.stringify(backup).includes('Momentum'));assert(!('documents' in backup));assert.deepEqual(backup.deleted_notes,[id]);assert.throws(()=>v.restoreNotes(current,current));assert.deepEqual(v.restoreNotes(current,old).documents,current.documents);
 const withdrawn=v.classifyDocument(current,id3,3,false,'');assert.deepEqual(v.restoreNotes(withdrawn,old).documents,withdrawn.documents);assert.deepEqual(v.documentExcerpts(v.restoreNotes(withdrawn,old),scope,'momentum'),[]);
 const removed=v.deleteDocument(withdrawn,id3,4);assert.deepEqual(v.restoreNotes(removed,old).documents,[]);
 const salt=c.getRandomValues(new Uint8Array(16)),pw='current private passphrase',key=await v.derive(pw,salt,c);const encrypted=await v.seal(current,scope,key,salt,c);assert(!encrypted.includes('Momentum'));assert.deepEqual((await v.open(encrypted,scope,pw,c)).data,current);
 console.log('PASS: encrypted note tombstones, exact replay, safe additions, divergent notes/deletions, account isolation, limits and document exclusion with permission withdrawal/deletion.');
 // Actual UI in a disconnected, previously opened local notes workspace.
 class El{constructor(){this.events={};this.children=[];this.value='';this.checked=false;this.isConnected=true;}addEventListener(n,f){(this.events[n]??=[]).push(f);}async emit(n,e={}){for(const f of this.events[n]??[])await f(e);}replaceChildren(...n){this.children=n;}append(...n){this.children.push(...n);}add(n){this.children.push(n);}removeAttribute(){}querySelector(){return {value:'csrf'};}}
 const ids={},get=id=>ids[id]??=new El(),doc=new El(),win=new El(),root=get('cw-material'),$=n=>get('cw-m-'+n);doc.getElementById=get;doc.createElement=()=>new El();doc.visibilityState='visible';root.dataset={scope,expiry:String(Math.floor(Date.now()/1000)+600),marker:'marker',generation:'/generate'};
 const store='cw.notes.r143.'+scope,map=new Map([[store,encrypted]]),storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};let checks=0,network=0;
 const ctx={document:doc,crypto:c,navigator:{onLine:false,locks:{request:async(k,o,f)=>f()}},localStorage:storage,TextEncoder,TextDecoder,Uint8Array,Date,DOMException,AbortController,Option:class{constructor(t,v){this.text=t;this.value=v;}},btoa,atob,addEventListener:win.addEventListener.bind(win),setTimeout:()=>1,clearInterval:()=>{},location:{hash:''},cwCheckStudyAccessR155:async()=>{checks++;},fetch:async()=>{network++;throw Error('Offline');},confirm:()=>true};
 vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../backend/accounts/static/accounts/study_material_r143.js'),'utf8'),ctx);
 $('password').value=pw;await $('unlock').emit('click');$('doc-list').value=id3;await $('doc-list').emit('change');$('doc-query').value='momentum';await $('doc-search').emit('click');assert.match($('doc-result').textContent,/Momentum is conserved/);assert.equal(network,0);assert(checks>0);
 await win.emit('offline');assert.equal($('doc-result').textContent,'');$('doc-query').value='momentum';await $('doc-search').emit('click');assert.match($('doc-result').textContent,/Momentum/);
 // Other tab revokes, then storage notification clears stale UI. No remote or model request.
 map.set(store,await v.seal(withdrawn,scope,key,salt,c));await win.emit('storage',{key:store});assert.equal($('doc-result').textContent,'');assert.equal($('content').hidden,true);assert.equal(network,0);
 console.log('PASS: actual opened local document UI while offline, zero fetches, offline transition clear, fresh local retrieval and storage invalidation.');
})().catch(e=>{console.error(e);process.exitCode=1;});
