'use strict';
const a=require('node:assert/strict'),n=require('../backend/accounts/static/accounts/academic_numeric_r211.js'),rows=require('./fixtures/academic_advanced_m37c.json');
for(const r of rows){const x=n.answer(r.q,{plus:true});a.equal(x.status,r.status,r.q);a.equal(x.advanced,true,r.q);if(r.status==='ok'){a.equal(x.method,r.method,r.q);a.equal(x.unit??null,r.unit,r.q);a(Math.abs(x.value-r.value)<=Math.max(1e-30,Math.abs(r.value)*1e-6),r.q);a.match(n.message(x),/Approximate result/);}else{a.equal(x.value,undefined);a.match(n.message(x),/No result is assumed/);}a.equal(n.answer(r.q).status,'restricted',r.q);}
console.log(`PASS: ${rows.length} shared advanced domain vectors and ${rows.length} Free access denials; existing local scalar adapter, no model.`);
