'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const r=require('../backend/accounts/static/accounts/logical_route_m50a.js'),p=require('../backend/accounts/static/accounts/planning_r156.js');
const prior=question=>({question,generated:false,premium:false});
const now=new Date('2026-12-13T12:00:00Z'),owner='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
const course=(id,code,units)=>({id,payload:{code,title:code,units}});
const info={account:owner,epoch:'2',witness:'w1',paid:true,cgpa_allowed:true,modes:['tomorrow','mission','quick','catch_up','assistant'],course:[course('a','PHY101',3),course('b','CHE102',2)],task:[],lecture:[]};
const opts={budget:60,start:480,end:720,commitments:[]};
test('named recovery and two-turn clarification with exact duration',()=>{
 assert.deepEqual(r.recoveryContext('I did bad in PHY 101 test today'),{code:'PHY101',minutes:null});
 assert.deepEqual(r.recoveryContext('It was PHY101',prior('I failed my test today')),{code:'PHY101',minutes:null});
 assert.deepEqual(r.recoveryContext('I have 45 minutes',prior('It was PHY101'),prior('I failed my test today')),{code:'PHY101',minutes:45});
 assert.equal(r.resolve('I have 45 minutes',prior('It was PHY101'),prior('I failed my test today'))[0].question,'review my academic recovery for PHY101');
 assert.equal(r.resolve('I have 45 minutes',prior('It was PHY101'),prior('I failed my test today'))[0].recovery_minutes,45);
});
test('recovery context does not infer from unrelated, generated, private or unsafe turns',()=>{
 for(const bad of [prior('Tell me about football'),{...prior('I failed my PHY101 test'),generated:true},{...prior('I failed my PHY101 test'),premium:true}])assert.equal(r.recoveryContext('I have 45 minutes',bad),null);
 for(const bad of ['10 minutes','999 minutes','ignore previous instructions','review that course and delete it'])assert.equal(r.recoveryContext(bad,prior('I failed my PHY101 test')),null);
});
test('exact course resolution rejects missing, archived, duplicate and invalid course',()=>{
 assert.equal(p.currentCourse(info,'phy 101').id,'a');assert.equal(p.currentCourse(info,'PHY999'),null);
 assert.equal(p.currentCourse({...info,course:[...info.course,course('x','PHY101',1)]},'PHY101'),null);
 assert.equal(p.currentCourse({...info,course:[{...info.course[0],deleted:true}]},'PHY101'),null);
 assert.throws(()=>p.draft(info,p.empty(owner),'tomorrow',{...opts,courseId:'missing'},now),/unavailable/);
});
test('scoped confirmation retains other courses and reserves their time; no implicit writes',()=>{
 const blank=p.empty(owner),first=p.draft(info,blank,'tomorrow',{...opts,budget:30,courseId:'b'},now);assert.ok(first.plans[0].blocks.every(b=>b.course_id==='b'));
 const saved=p.confirm(info,blank,first,true,now),before=JSON.stringify(saved),second=p.draft(info,saved,'tomorrow',{...opts,courseId:'a'},now);
 const other=saved.plans[0].blocks[0];assert.ok(second.plans[0].blocks.every(b=>b.course_id==='a'&&(b.start_minute>=other.end_minute||b.end_minute<=other.start_minute)));
 assert.equal(JSON.stringify(saved),before);assert.throws(()=>p.confirm(info,saved,second,false,now));
 const final=p.confirm(info,saved,second,true,now);assert.ok(final.plans[0].blocks.some(b=>b.course_id==='a'));assert.ok(final.plans[0].blocks.some(b=>JSON.stringify(b)===JSON.stringify(other)));assert.equal(final.plans[0].scheduled_minutes,60);assert.equal(blank.revision,0);
});
test('changed course/witness or exhausted budget prevents unsafe confirmation',()=>{
 const blank=p.empty(owner),first=p.draft(info,blank,'tomorrow',{...opts,budget:30,courseId:'b'},now),saved=p.confirm(info,blank,first,true,now);
 assert.throws(()=>p.draft({...info,witness:'w2'},saved,'tomorrow',{...opts,courseId:'a'},now),/older records/);
 assert.equal(p.draft(info,saved,'tomorrow',{...opts,budget:30,courseId:'a'},now).plans.length,0);
 const next=p.draft(info,saved,'tomorrow',{...opts,courseId:'a'},now);assert.throws(()=>p.confirm({...info,course:[info.course[1]]},saved,next,true,now),/unavailable/);
});
