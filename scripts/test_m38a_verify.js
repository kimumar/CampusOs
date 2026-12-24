'use strict';
const a=require('node:assert/strict'),n=require('../backend/accounts/static/accounts/academic_numeric_r211.js'),rows=require('./fixtures/academic_verification_m38a.json');
for(const r of rows){const x=n.answer(r.q,{plus:true});a.equal(x.status,r.status,r.q);a.equal(x.verification,true,r.q);a.equal(n.advancedRequest(r.q),true,r.q);if(r.value===null)a.equal(x.value,undefined,r.q);else{a(Math.abs(x.value-r.value)<=Math.abs(r.value)*1e-6,r.q);a.equal(x.unit??null,r.unit,r.q);}a(n.message(x).length>0);a.equal(n.answer(r.q).status,'restricted',r.q);}
console.log(`PASS: ${rows.length} local verification cases and Free denials, invalid roots and dimensions.`);

a.deepEqual(n.answer('verify root x=3 in x^2=4',{plus:true}).candidates,[-2,2]);a.match(n.message(n.answer('verify root x=3 in x^2=4',{plus:true})),/Rechecked polynomial candidates: x = -2, 2/);
