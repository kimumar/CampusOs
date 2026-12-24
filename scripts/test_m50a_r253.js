'use strict';
const assert=require('node:assert/strict'),r=require('../backend/accounts/static/accounts/logical_route_m50a.js'),ev=require('../backend/accounts/static/accounts/academic_numeric_r211.js');
const cases=[['Abeg show my cources','record','courses'],['wetin be my timetabel','record','timetable'],['show my tasks for PHY 101','record','tasks'],['plan my study for tomorrow for 60 minutes','plan',null],['calculate 2+2','numeric',null]];
for(const [q,k,i] of cases){const p=r.plan(q,null);assert.equal(p[0].kind,k);if(i)assert.equal(p[0].intent,i);}
assert.equal(r.plan('show my courses and calculate 2+2 and study tomorrow for 60 minutes',null).length,3);
assert.match(r.numeric(r.plan('calculate 2+2 and then calculate 3*4',null),ev),/4\.[\s\S]*12\./);
assert.match(r.numeric(r.plan('if 3 < 2 then calculate 1/0',null),ev),/Condition false/);
assert.match(r.numeric(r.plan('repeat',{question:'calculate 9*7',generated:false,premium:false}),ev),/63/);
for(const q of ['show my courses and delete my tasks','show my courses and not show my tasks','show my courses and "show my tasks"','calculate 2+2 and explain gravity','calculate 1 and calculate 2 and calculate 3 and calculate 4','plan my study for tomorrow','show my courses and withdraw'])assert.equal(r.plan(q,null),null,q);
assert.equal(r.plan('repeat',{question:'calculate 1+2',generated:true,premium:false}),null);assert.equal(r.plan('repeat',{question:'repeat',generated:false,premium:false}),null);
assert.equal(r.numeric(r.plan('calculate 1/0',null),ev),null);assert.equal(r.numeric(r.plan('show my courses',null),ev),null);
console.log('M50A local routing cases passed');
