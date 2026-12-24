'use strict';
const assert=require('node:assert/strict'),{webcrypto:crypto}=require('node:crypto');
const notes=require('../backend/accounts/static/accounts/study_material_r143.js'),chat=require('../backend/accounts/static/accounts/chat_vault_r161.js');
(async()=>{
 const scope='a'.repeat(64), password='test long passphrase', map=new Map(),key='cw.notes.r143.'+scope;let denied=false,revoked=false;
 const storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>{if(denied)throw Error('quota');map.set(k,v);}},locks={request:async(k,opt,fn)=>fn()};
 const p={scope,password,course:{id:'course-1',name:'ENG101'},question:'What is heat?',answer:'Heat is energy transfer.',generated:true,storage,locks,crypto,guard:()=>{},authorize:async()=>!revoked};
 const first=await notes.appendAnswer(p),raw=map.get(key);assert(!raw.includes('energy transfer'));let data=(await notes.open(raw,scope,password,crypto)).data;assert.equal(data.notes[0].id,first);assert.equal(data.notes[0].course_id,'course-1');assert(data.notes[0].text.includes('unverified draft'));
 await assert.rejects(notes.appendAnswer({...p,password:'wrong passphrase'}));assert.equal(map.get(key),raw);
 await assert.rejects(notes.open(raw,'b'.repeat(64),password,crypto));
 revoked=true;await assert.rejects(notes.appendAnswer(p),/access changed/);assert.equal(map.get(key),raw);revoked=false;
 denied=true;await assert.rejects(notes.appendAnswer(p),/quota/);assert.equal(map.get(key),raw);denied=false;
 await assert.rejects(notes.appendAnswer({...p,locks:{request:async(k,o,fn)=>{map.set(key,'concurrent');return fn();}}}),/Another tab/);assert.equal(map.get(key),'concurrent');map.set(key,raw);
 await assert.rejects(notes.appendAnswer({...p,course:{id:'',name:'ENG'}}));assert.equal(map.get(key),raw);
 const second=await notes.appendAnswer({...p,generated:false,answer:'Second independent note.'});assert.notEqual(first,second);data=(await notes.open(map.get(key),scope,password,crypto)).data;assert.equal(data.notes.length,2);assert.equal(data.notes[0].id,first);
 const account='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',id='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';let state=chat.newChat(chat.empty(account),id,'Study',0);state=chat.remove(state,id);assert.equal(state.chats.length,0);assert.equal((await notes.open(map.get(key),scope,password,crypto)).data.notes.length,2);
 console.log('PASS: real AES-GCM independent course notes, wrong password and account rejection, revoked access, CAS conflict, quota failure, preservation and chat deletion independence.');
})().catch(e=>{console.error(e);process.exitCode=1});
