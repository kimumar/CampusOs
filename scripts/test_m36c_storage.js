'use strict';
const assert=require('node:assert/strict');
const v=require('../backend/accounts/static/accounts/study_material_r143.js');
const scope='a'.repeat(64), id=n=>`${String(n).padStart(8,'0')}-aaaa-aaaa-aaaa-aaaaaaaaaaaa`, pdf=s=>new TextEncoder().encode('%PDF-1.4\n'+s);
const empty={version:1,scope,notes:[]};
let data=v.addDocument(empty,id(1),'Small.pdf',pdf('one'));
const initial=v.documentStorage(data,scope);assert.equal(initial.count,1);assert.equal(initial.available+initial.used,initial.limit);assert.equal(initial.availableDocuments,19);
assert.strictEqual(v.addDocument(data,id(2),'Duplicate.pdf',pdf('one')),data);
data=v.addDocument(data,id(2),'Larger.pdf',pdf('longer '.repeat(50)));
assert.equal(v.sortedDocuments(data,scope,true)[0].id,id(2));assert.equal(data.documents[0].id,id(1));assert.equal(v.sortedDocuments(data,scope,false)[0].id,id(1));
const old=v.documentStorage(data,scope).used;data=v.classifyDocument(data,id(1),1,true,'PHY101');data=v.prepareDocument(data,id(1),2,'Energy is conserved in a closed system. Momentum is the product of mass and velocity.');assert(v.documentStorage(data,scope).used>old);
const prepared=v.documentStorage(data,scope).used;data=v.classifyDocument(data,id(1),3,false,'');assert(v.documentStorage(data,scope).used<prepared);data=v.deleteDocument(data,id(1),4);assert.equal(v.documentStorage(data,scope).count,1);
assert.throws(()=>v.documentStorage(data,'b'.repeat(64)),/Different account/);assert.throws(()=>v.sortedDocuments(data,'b'.repeat(64),true));
for(let n=1,s=empty;n<=20;n++){s=v.addDocument(s,id(n),'Document.pdf',pdf(String(n)));assert.equal(v.documentStorage(s,scope).warning,n>=19?95:n>=16?80:0);if(n===20)assert.throws(()=>v.addDocument(s,id(21),'Extra.pdf',pdf('extra')),/document library/);}
function atBytes(target){const notes=Array.from({length:9},(_,i)=>({id:id(i+30),title:'Note',text:'x',updated:0}));const data={...empty,notes};let remaining=target-v.documentStorage(data,scope).used;for(const n of notes){const extra=Math.min(63999,remaining);n.text+='x'.repeat(extra);remaining-=extra;}assert.equal(remaining,0);assert.equal(v.documentStorage(data,scope).used,target);return data;}
for(const [n,level] of [[Math.ceil(v.MAX_VAULT*.8)-1,0],[Math.ceil(v.MAX_VAULT*.8),80],[Math.ceil(v.MAX_VAULT*.95)-1,80],[Math.ceil(v.MAX_VAULT*.95),95],[v.MAX_VAULT,95]]){const s=atBytes(n);assert.equal(v.documentStorage(s,scope).warning,level);if(n===v.MAX_VAULT)assert.throws(()=>v.addDocument(s,id(1),'Extra.pdf',pdf('extra')),/Local vault limit/);}
assert.throws(()=>v.addDocument(empty,id(1),'Big.pdf',new Uint8Array(v.MAX_DOCUMENT+1)),/https:\/\/worklife-tools.online\//);
assert.match(v.documentImportAdvice(),/no file is sent automatically/);
console.log('PASS M36C: exact duplicate no growth, nonmutating sorting, derived storage/revocation/deletion, account isolation, count and byte boundary warnings and oversize guidance.');
