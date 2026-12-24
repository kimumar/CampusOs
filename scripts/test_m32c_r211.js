'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const numeric=require('../backend/accounts/static/accounts/academic_numeric_r211.js');
const rows=require('./fixtures/academic_numeric_r211.json');
for(const row of rows){const r=numeric.answer(row.q);assert.equal(r?.status??null,row.status,row.q);if(row.status==='ok'){assert(Math.abs(r.value-row.value)<=1e-12*Math.max(1,Math.abs(row.value)),row.q);assert.equal(r.unit,row.unit);assert.match(numeric.message(r),/Approximate result/);}}
for(const q of ['('.repeat(20)+'1'+')'.repeat(20),'1+'.repeat(90)+'1','2^101','0^-1','calculate 1e999','calculate 2+alert(1)'])assert.equal(numeric.answer(q).status,'unsupported',q);
console.log(`PASS: ${rows.length} shared vectors plus 6 bounded-input cases; local scalar adapter, no network or model.`);
