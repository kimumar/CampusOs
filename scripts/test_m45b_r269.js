'use strict';
const assert=require('node:assert/strict'),{webcrypto:crypto}=require('node:crypto');
const notes=require('../backend/accounts/static/accounts/study_material_r143.js'),{create}=require('../backend/accounts/static/accounts/study_reuse_m35b.js');
(async()=>{
 const scope='a'.repeat(64),other='b'.repeat(64),pass='synthetic passphrase',id='11111111-1111-4111-8111-111111111111',doc='22222222-2222-4222-8222-222222222222',now=1760000000000;
 let old={version:1,scope,notes:[{id,title:'Synthetic',text:'Private old material',updated:now}]};
 let v=notes.addDocument(old,doc,'synthetic.pdf',new TextEncoder().encode('%PDF-1.4\nsource'));v=notes.classifyDocument(v,doc,1,true,'');v=notes.prepareDocument(v,doc,2,'Entropy is a state function.');
 const hit=notes.documentExcerpts(v,scope,'entropy')[0];assert(hit);assert(notes.documentHitCurrent(v,scope,hit));
 const cleared=notes.clearVault(v);assert.deepEqual(cleared.notes,[]);assert.deepEqual(cleared.documents,[]);assert.deepEqual(new Set(cleared.deleted_notes),new Set([id,doc]));assert(!JSON.stringify(cleared).includes('Private old material'));assert(!notes.documentHitCurrent(cleared,scope,hit));assert.deepEqual(notes.restoreNotes(cleared,old).notes,[]);
 const salt=crypto.getRandomValues(new Uint8Array(16)),key=await notes.derive(pass,salt,crypto),encrypted=await notes.seal(cleared,scope,key,salt,crypto),reopened=(await notes.open(encrypted,scope,pass,crypto)).data;
 assert.deepEqual(notes.restoreNotes(reopened,old).notes,[]);await assert.rejects(notes.open(encrypted,other,pass,crypto));assert.throws(()=>notes.restoreNotes(cleared,{...old,scope:other}));
 const deleted=notes.deleteDocument(v,doc,3);assert(deleted.deleted_notes.includes(doc));assert.throws(()=>notes.addDocument(deleted,doc,'synthetic.pdf',new TextEncoder().encode('%PDF-1.4\nsource')));
 assert.deepEqual(notes.notesOnly(cleared).deleted_notes,cleared.deleted_notes);
 const cache=create(()=>now),data={action:'generate',excerpt:'Entropy is a state function of a thermodynamic system.',question:'Explain entropy',mode:'explain',consent:true},source='owner:m50c-source-witness:rev1',p=cache.prepare(source,data),r={generated:true,verified:false,generation_tier:'plus',answer:data.excerpt,evidence:data.excerpt,evidence_start:0,source_sha256:'a'.repeat(64),practice_question:'',reuse_receipt:`m50c3.${now/1000+300}.a.b.${'a'.repeat(64)}.${'b'.repeat(64)}`};
 cache.clearAcademic();assert.throws(()=>cache.complete(p,r),/access changed/);assert.equal(cache.prepare(source,data).data.reuse_receipt,undefined);
 cache.complete(cache.prepare(source,data),r);assert(cache.prepare(source,data).data.reuse_receipt);const hitPending=cache.prepare(source,data);cache.clearAcademic();assert.throws(()=>cache.complete(hitPending,{reuse_approved:true,reuse_receipt:r.reuse_receipt}));
 const ordinary=cache.prepare('owner',{action:'ask',question:'Calculate 2+3'});cache.clearAcademic();assert.deepEqual(cache.complete(ordinary,{generated:false}),{generated:false});
 console.log('PASS: encrypted full-clear deletion witnesses, stale restore denial, document deletion identity, cross-account denial and in-flight source cache invalidation.');
})().catch(e=>{console.error(e);process.exitCode=1;});
