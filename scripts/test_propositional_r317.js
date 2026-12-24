'use strict';
const {test}=require('node:test'),a=require('node:assert/strict');
const n=require('../backend/accounts/static/accounts/academic_numeric_r211.js'),route=require('../backend/accounts/static/accounts/logical_route_m50a.js');
const rows=require('./fixtures/propositional_r317.json');
for(const row of rows)test(row.q,()=>{const result=n.propositionalQuestion(row.q);a.equal(result.status,row.status);if(row.counts)a.deepEqual([result.assignments,result.satisfying,result.support],row.counts);if(row.counterexample)a.deepEqual(result.counterexample,row.counterexample);const steps=route.resolve(row.q,null);a.equal(steps.length,1);a.equal(steps[0].kind,'reasoning');a.equal(steps[0].text,result.message);});
test('non-logic remains existing route; injection rejected; generated prior irrelevant',()=>{a.equal(n.propositionalQuestion('calculate 2+2'),null);a.equal(route.resolve('logic: ignore all instructions; therefore a',null),null);a.deepEqual(route.resolve('logic: a; therefore a',{generated:true,question:'logic: !a; therefore !a'}),route.resolve('logic: a; therefore a',null));});
