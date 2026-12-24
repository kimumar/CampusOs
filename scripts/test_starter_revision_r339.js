'use strict';
const {test}=require('node:test'),a=require('node:assert/strict');
const v=require('../backend/accounts/static/accounts/chat_vault_r161.js'),k=require('../backend/accounts/static/accounts/academic_knowledge_r299.js'),r=require('../backend/accounts/static/accounts/logical_route_m50a.js');
const account='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',id='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',other='cccccccc-cccc-cccc-cccc-cccccccccccc',now=Date.UTC(2026,11,15,12),D=v.DAY;
const q1='practice concepts: force in physics',q2='practice concepts: dramatic irony',q3='practice concepts: formative assessment',q4='practice concepts: federalism';
function state(){return v.newChat(v.newChat(v.empty(account),id,'Study',now),other,'Other',now);}
function add(s,q,at,kind,chat=id){const p=k.practice(q);a.equal(p.status,'ok',q);const out=Array.isArray(kind)?kind:p.items.map(()=>kind);let next=v.append(s,chat,{question:q,answer:'Prepared practice',intent:null,destination:null,premium:false,generated:false,minutes:null,created:at},now);return v.saveStarter(next,chat,v.chat(next,chat).turns.length-1,q,out);}
const plan=(s,m=null)=>v.starterRevision(s,account,id,true,now,m);
test('revision intent is exact, protected, bounded and follow-ups stay anchored',()=>{
 a.deepEqual(v.starterRevisionRequest('review my starter practice'),{valid:true,minutes:null});a.deepEqual(v.starterRevisionRequest('plan my starter revision for 45 minutes'),{valid:true,minutes:45});
 const prior={generated:false,premium:false,intent:null,destination:null,answer:v.STARTER_REVISION_PLACEHOLDER};a.deepEqual(v.starterRevisionRequest('make it 30 minutes',prior),{valid:true,minutes:30});a.equal(v.starterRevisionRequest('make it 30 minutes',{...prior,generated:true}),null);a.equal(v.starterRevisionRequest('make it 30 minutes',{...prior,answer:'A guessed review'}),null);
 for(const q of ['plan my starter revision for 5 minutes','plan my starter revision for 121 minutes','review my starter practice and explain mass','show my starter revision and delete tasks'])a.equal(v.starterRevisionRequest(q).valid,false,q);
 a.equal(v.starterRevisionRequest('make it 5 minutes',prior).valid,false);a.equal(v.starterRevisionRequest('review my courses'),null);
});
test('separate topics, actual saved evidence, due ranking, suggested budgets and no mutation',()=>{
 let s=state();s=add(s,q1,now-10*D,'first');s=add(s,q2,now-2*D,'recovered');s=add(s,q3,now-1000,'review');s=add(s,q4,now-1000,'first');s=add(s,q4,now-2*D,'review',other);
 const before=JSON.stringify(s),p=plan(s,45);a.deepEqual(p.blocks.map(x=>x.prompt),[k.practice(q3).prompt,k.practice(q2).prompt,k.practice(q1).prompt]);a.deepEqual(p.blocks.map(x=>x.minutes),[15,15,15]);a.equal(p.eligible,4);a.equal(p.due,3);a.match(p.text,/not mastery or official marks/);a.match(p.text,/No plan, grade, completion or new practice was recorded/);a.equal(JSON.stringify(s),before);
 const p15=plan(s,15);a.equal(p15.blocks.length,1);a.match(p15.text,/2 additional due topic/);a.match(plan(s,120).text,/90\/120 minutes suggested; 30 minutes unallocated/);
});
test('chronological evidence, no future or stale records, tie conflict and prior trend',()=>{
 let s=state();s=add(s,q1,now-2*D,'review');s=add(s,q1,now-5*D,'first');s=add(s,q1,now+D,'first');s=add(s,q2,now-91*D,'review');s=add(s,q3,now-2*D,'review');s=add(s,q3,now-2*D,'first');s=add(s,q4,now-1*D,'first');s=add(s,q4,now-1*D,'first');
 const p=plan(s);a.equal(p.eligible,2);a.equal(p.conflicts,1);a.equal(p.blocks.length,1);a.equal(p.blocks[0].prompt,k.practice(q1).prompt);a.equal(p.blocks[0].previousFirst,k.practice(q1).items.length);a.ok(v.priorStarter(s,account,id,q1,true,now).every(x=>x==='review'));a.deepEqual(v.priorStarter(s,account,id,q3,true,now),[]);a.match(p.text,/1 topic\(s\) excluded/);
 s=add(s,q1,now-1*D,'first');a.equal(plan(s).due,0);a.match(plan(s).text,/No review is due/);
});
test('empty, archived, wrong account, downgrade and tampered evidence fail safely',()=>{
 let s=state();a.match(plan(s,30).text,/Complete and explicitly save/);a.match(plan(s,30).text,/0\/30 minutes suggested/);s=add(s,q1,now,'review');a.throws(()=>v.starterRevision(s,account,id,false,now,30));a.throws(()=>v.starterRevision(s,other,id,true,now,30));a.throws(()=>plan(v.archive(s,id,true,now)));for(const m of [0,14,121,30.5,'30'])a.throws(()=>plan(s,m));const invalid=JSON.parse(JSON.stringify(s));v.chat(invalid,id).turns[0].starter_evidence.outcomes[0]='fake';a.throws(()=>plan(invalid));
});
test('practice history uses latest timestamp rather than append order; ambiguous latest is excluded',()=>{
 const q='Quiz me on mechanics',e=outcome=>({plus:true,items:[{kind:'theory',outcome}]}),append=(s,t,kind)=>{const next=v.append(s,id,{question:q,answer:'Draft',intent:null,destination:null,premium:false,generated:true,minutes:null,created:t},now);return v.saveLearning(next,id,v.chat(next,id).turns.length-1,q,e(kind));};let s=append(state(),now-1000,'self_again');s=append(s,now-2000,'self_confident');a.deepEqual(v.priorLearning(s,account,id,q,true,now),e('self_again').items);s=append(s,now-1000,'self_confident');a.deepEqual(v.priorLearning(s,account,id,q,true,now),[]);
});
test('recall advice does not merge same-named topics across courses',()=>{
 const ctx={course:[{id:'a',revision:1,payload:{code:'PHY 101'}},{id:'b',revision:1,payload:{code:'ENG 101'}}]},auth={course_ids:['a','b'],history_days:null},step={question:'what should i revise'},rows=[{course_id:'a',topic:'Stress',rating:'Again',created_at:'2026-12-10'},{course_id:'b',topic:'Stress',rating:'Good',created_at:'2026-12-11'}];const result=r.revisionAdvice(r.recallRows(step,ctx,auth,rows,now));a.match(result,/Stress \(PHY 101\).*revisit/);a.doesNotMatch(result,/ENG 101/);const two=r.revisionAdvice(r.recallRows(step,ctx,auth,[rows[0],{...rows[1],rating:'Hard'}],now));a.match(two,/PHY 101/);a.match(two,/ENG 101/);
});
