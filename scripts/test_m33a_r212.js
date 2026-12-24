'use strict';
const assert=require('node:assert/strict'),numeric=require('../backend/accounts/static/accounts/academic_numeric_r211.js'),rows=require('./fixtures/academic_algebra_r212.json');
function compare(a,e,q){if(Array.isArray(e)){assert.equal(a.length,e.length,q);e.forEach((x,i)=>compare(a[i],x,q));}else assert(Math.abs(a-e)<=Math.max(1e-13,Math.abs(e)*1e-12),`${q}: ${a} != ${e}`);}
for(const row of rows){const r=numeric.answer(row.q);assert.equal(r?.status??null,row.status,row.q);if(row.status==='ok'){assert.equal(r.kind,row.kind,row.q);const k=Object.hasOwn(row,'values')?'values':'value';compare(r[k],row[k],row.q);assert.match(numeric.message(r),/Approximate result/);}else if(row.status)assert.match(numeric.message(r),/No result is assumed|real/);}
console.log(`PASS: ${rows.length} shared algebra/statistics/matrix vectors.`);
