'use strict';
const assert=require('node:assert/strict'),{webcrypto:c,createHash,randomUUID}=require('node:crypto');
const v=require('../backend/accounts/static/accounts/study_material_r143.js');
const scope='a'.repeat(64), hash=x=>createHash('sha256').update(x).digest('hex');
(async()=>{
 let lib={version:1,scope,notes:[]};
 function add(name,course,text){const id=randomUUID(),original=new TextEncoder().encode('%PDF-1.4\n'+name);lib=v.addDocument(lib,id,name,original);lib=v.classifyDocument(lib,id,1,true,course);lib=v.prepareDocument(lib,id,2,text);return id;}
 const deniedText='Momentum equals mass times velocity in classical mechanics. Other information is included here.';
 for(let i=0;i<6;i++)add('Denied '+i,'denied',deniedText);
 const allowedText='An introductory section describes waves. Momentum is conserved when the net external force is zero. Other information follows.';
 const id=add('Authorized notes','allowed',allowedText);
 assert.equal(v.documentGenerationPassage(lib,scope,'momentum').course_id,'denied');
 const calls=[];const hit=await v.authorizedDocumentPassage(lib,scope,'momentum',async cid=>{calls.push(cid);return cid==='allowed';},()=>{},c);
 assert.equal(hit.document_key,id);assert.equal(hit.title,'Authorized notes');assert.equal(hit.page,0);assert.equal(hit.revision,3);assert.equal(hit.text,allowedText.slice(hit.start,hit.end));assert.equal(hit.prepared_sha256,hash(allowedText));assert.equal(hit.passage_sha256,hash(hit.text));assert.equal(hit.original_sha256,hash('%PDF-1.4\nAuthorized notes'));assert.deepEqual(calls,['denied','allowed']);
 assert.equal(await v.authorizedDocumentPassage(lib,scope,'momentum',async()=>false,()=>{},c),null);
 assert.equal(await v.authorizedDocumentPassage(lib,scope,'unrelated',async()=>true,()=>{},c),null);
 assert.equal(v.documentHitCurrent(lib,scope,{...hit,title:'forged'}),false);
 assert.equal(v.documentHitCurrent(v.deleteDocument(lib,id,3),scope,hit),false);
 assert.equal(v.documentHitCurrent(v.classifyDocument(lib,id,3,false,''),scope,hit),false);
 await assert.rejects(v.documentWitness(lib,'b'.repeat(64),hit,c));
 await assert.rejects(v.authorizedDocumentPassage(lib,scope,'momentum',async()=>true,()=>{throw Error('revoked');},c),/revoked/);
 assert.deepEqual(v.evidenceLocation('😀 abc abc','abc',6),{start:7,end:10});
 for(const off of [-1,1,7,1.5,undefined])assert.throws(()=>v.evidenceLocation('😀 abc abc','abc',off));
 assert.throws(()=>v.evidenceLocation('😀 abc abc','',2));
 function fixture(pages,missing=false,body='BT (Readable source) Tj ET'){
  let s='%PDF-1.4\n';for(let i=1;i<=pages;i++)s+=`${i} 0 obj\n<< /Type /Page /Contents ${missing&&i===pages?999:100} 0 R >>\nendobj\n`;
  s+=`100 0 obj\n<< /Length ${body.length} >>\nstream\n${body}\nendstream\nendobj\n%%EOF`;return new TextEncoder().encode(s);
 }
 assert.equal(await v.pdfText(fixture(30)),'Readable source');assert.equal(await v.pdfText(fixture(31)),'');assert.equal(await v.pdfText(fixture(2,true)),'');assert.equal(await v.pdfText(fixture(1,false,'BT '+ '(abcdefghijklmnopqrstuvwxyz) Tj '.repeat(1200)+' ET')),'');
 console.log('PASS M39B: authorized ranking, SHA-256 original/prepared/passage witnesses, exact Unicode evidence offset, revision/title/delete/account invalidation, missing sources and bounded PDF extraction.');
})().catch(e=>{console.error(e);process.exitCode=1;});
