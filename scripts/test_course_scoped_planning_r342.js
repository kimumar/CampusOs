'use strict';
const {test}=require('node:test'),a=require('node:assert/strict'),r=require('../backend/accounts/static/accounts/logical_route_m50a.js'),p=require('../backend/accounts/static/accounts/planning_r156.js');
const q='study tomorrow for 60 minutes from 08:00 to 12:00 for PHY 101',prior=(question,answer='What study window is available?')=>({question,answer,generated:false,premium:false});
test('scoped plan, durations, day, course and window corrections remain scoped',()=>{
 const x=r.resolve(q,null)[0];a.equal(x.course_code,'PHY 101');a.equal(x.minutes,60);a.equal(x.day,'tomorrow');
 for(const [prompt,expected] of [['make it 45 minutes',{minutes:45,course_code:'PHY 101'}],['actually use today',{day:'today',course_code:'PHY 101'}],['correct the course to ENG 101',{course_code:'ENG 101',minutes:60}],['correct the study window to 09:00 to 11:00',{course_code:'PHY 101',start:540,end:660}]]){
  const y=r.resolve(prompt,prior(q))[0];for(const [k,v] of Object.entries(expected))a.equal(y[k],v,prompt);
 }
 const z=r.resolve('from 08:00 to 12:00',prior('study tomorrow for 60 minutes for PHY 101'))[0];a.equal(z.course_code,'PHY 101');a.equal(z.start,480);a.equal(z.end,720);
 a.equal(r.resolve('correct the course to ENG 101',null)[0].kind,'reasoning');
 a.equal(r.resolve('show my tasks for PHY 101 and '+q,null).length,2);
});
test('scoped requests and invalid follow-ups are protected from generic generation',()=>{
 for(const s of [q,'calculate 2+2 and '+q,'study tomorrow for 999 minutes for PHY101','study today for 60 minutes from 25:00 to 26:00 for PHY101'])a.equal(r.scopedPlanRequest(s),true,s);
 for(const s of ['make it 45 minutes','from 08:00 to 12:00','repeat'])a.equal(r.scopedPlanRequest(s,prior(q)),true);
 a.equal(r.scopedPlanRequest('Explain study planning'),false);a.equal(r.scopedPlanRequest('make it 45 minutes',{...prior(q),generated:true}),false);
});
const now=new Date('2026-12-13T12:00:00Z'),day=p.dateKey(new Date(2026,11,14)),course=(id,code,units)=>({id,revision:1,payload:{code,title:code,units}}),task=(id,c,title,done=false)=>({id,revision:1,payload:{course_id:c,title,kind:'assignment',due_at:'2026-12-16T12:00:00Z',done}}),info={account:'owner',epoch:'e',witness:'w',paid:true,modes:['tomorrow','assistant'],course:[course('a','PHY 101',3),course('b','ENG 101',4)],task:[task('a1','a','Physics assignment'),task('b1','b','English assignment'),task('a2','a','Completed assignment',true)],lecture:[{payload:{course_id:'b',day:1,start_minute:480,end_minute:540}}]};
const opts={budget:90,start:480,end:720,courseId:'a'};
test('scope resolves against current exact course identity; unrelated deadlines excluded and all lectures preserved',()=>{
 const s=r.resolve(q,null)[0];a.deepEqual([...r.courseScope({question:'show my courses for '+s.course_code},info).ids],['a']);
 for(const rows of [[],[...info.course,course('c','PHY 101',2)],[{...info.course[0],deleted:true}],[{...info.course[0],review_required:true}],[{...info.course[0],payload:{...info.course[0].payload,archived:true}}]])a.equal(r.courseScope({question:'show my courses for PHY 101'},{...info,course:rows}).valid,false);
 const state=p.empty(info.account),before=JSON.stringify(state),preview=p.draft(info,state,'tomorrow',opts,now,[{id:'a',topics:['Force'],decline:true},{id:'b',topics:['Grammar'],decline:true}]),blocks=preview.plans.flatMap(x=>x.blocks);
 a(blocks.length>0);a(blocks.every(b=>b.course_id==='a'&&b.start_minute>=540&&b.end_minute<=720));a(blocks.some(b=>b.title.includes('Force')));a(blocks.every(b=>!b.title.includes('English')&&!b.title.includes('Grammar')&&!b.title.includes('Completed')));a.equal(JSON.stringify(state),before);
 a.throws(()=>p.draft({...info,course:[info.course[1]]},state,'tomorrow',opts,now));
});
test('other course plan blocks are preserved, stale blocks fail closed, no unapproved mutation',()=>{
 const state={...p.empty(info.account),plans:[{date:day,witness:'w',blocks:[{id:'b1',course_id:'b',title:'Existing English plan',start_minute:540,end_minute:570}]}]};
 const preview=p.draft(info,state,'tomorrow',opts,now),blocks=preview.plans.flatMap(x=>x.blocks);a(blocks.length>0&&blocks.every(b=>b.start_minute>=570));a(blocks.every(b=>b.course_id==='a'));a.throws(()=>p.confirm(info,state,preview,false,now));
 a.throws(()=>p.draft({...info,witness:'new'},state,'tomorrow',opts,now),/older records/);
});
