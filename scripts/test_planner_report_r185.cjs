const assert=require('node:assert/strict');const p=require('../backend/accounts/static/accounts/planning_r156.js');
const now=new Date('2026-12-11T23:10:00Z'),info={account:'a',report_allowed:true},b={id:'x',title:'Task',start_minute:60,end_minute:90};
const state={...p.empty('a'),plans:['2026-12-05','2026-12-06','2026-12-10','2026-12-11','2026-12-12','2026-12-12','2026-12-13','2026-02-31'].map(date=>({date,blocks:[b]})),completed:['2026-12-05:x','2026-12-06:x','2026-12-10:x','2026-12-11:x','2026-12-12:x','2026-12-12:x','2026-12-12:orphan','2026-12-13:x','2026-02-31:x']};
assert.deepEqual(p.weeklyProgress(info,state,now),{start:'2026-12-06',end:'2026-12-12',planned_blocks:4,completed_blocks:4,active_days:4,streak_days:3,scope:'local_planner_self_reported'});
assert.equal(p.weeklyProgress(info,{...state,completed:state.completed.filter(x=>x!=='2026-12-12:x')},now).streak_days,2);
assert.throws(()=>p.weeklyProgress({...info,report_allowed:false},state,now));assert.throws(()=>p.weeklyProgress({...info,account:'b'},state,now));
assert.throws(()=>p.weeklyProgress(info,{...state,revision:-1},now));console.log('PASS Lagos week, streak, duplicate/orphan/future exclusion, entitlement/account and invalid vault');
