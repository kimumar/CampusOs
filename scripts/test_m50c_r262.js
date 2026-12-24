'use strict';
const assert=require('node:assert/strict'),crypto=require('node:crypto'),a=require('../backend/accounts/static/accounts/logical_route_m50a.js'),{create}=require('../backend/accounts/static/accounts/study_reuse_m35b.js'),notes=require('../backend/accounts/static/accounts/study_material_r143.js');
const q='find in my notes: entropy and explain entropy using that passage';
assert.deepEqual(a.sourceResidual(a.resolve(q,null,null)),{question:'explain entropy',topic:'entropy'});assert.equal(a.generationResidual(a.resolve(q,null,null)),null);
assert.equal(a.sourceResidual(a.resolve('calculate 3*4 and explain entropy using that passage',null,null)),null);assert.equal(a.sourceResidual(a.resolve('define entropy from my documents and explain entropy using that passage',null,null)),null);
const excerpt='Entropy is a state function of a thermodynamic system.',digest=crypto.createHash('sha256').update(excerpt).digest('hex');
const response={answer:excerpt,evidence:excerpt,evidence_start:0,source_sha256:digest,practice_question:'',generated:true,verified:false,generation_tier:'plus',intent:null,destination:null,premium:false};
assert.equal(a.groundedResidual(response,excerpt,digest,notes.evidenceLocation,true),excerpt);
for(const changed of [{answer:excerpt+' Extra.'},{evidence_start:1},{source_sha256:'a'.repeat(64)},{context_clarification:true},{generation_tier:'free'},{practice_question:'Quiz'}])assert.equal(a.groundedResidual({...response,...changed},excerpt,digest,notes.evidenceLocation,true),null);
let now=100000;const c=create(()=>now),scope='["owner","m50c-source-witness","doc",1]',data={action:'generate',excerpt,question:'explain entropy',mode:'explain',consent:true},token=`m50c3.${Math.floor(now/1000)+300}.a.b.${'a'.repeat(64)}.${'b'.repeat(64)}`,r={...response,reuse_receipt:token};
assert.equal(c.prepare(scope,data).data.reuse_receipt,undefined);c.complete(c.prepare(scope,data),r);let hit=c.prepare(scope,data);assert.equal(hit.data.reuse_receipt,token);assert.equal(c.complete(hit,{reuse_approved:true,reuse_receipt:token,generation_tier:'plus',usage:{remaining:7}}).answer,excerpt);
for(const s of ['owner','["owner","m50c-source-witness","doc",2]','["other","m50c-source-witness","doc",1]']){c.complete(c.prepare(scope,data),r);assert.equal(c.prepare(s,data).data.reuse_receipt,undefined);}
c.complete(c.prepare(scope,data),r);assert.equal(c.prepare(scope,{...data,excerpt:excerpt+' Changed.'}).data.reuse_receipt,undefined);c.clearAcademic();assert.equal(c.prepare(scope,data).data.reuse_receipt,undefined);
c.complete(c.prepare(scope,data),{...r,answer:'Unsupported draft'});assert.equal(c.prepare(scope,data).data.reuse_receipt,undefined);
c.complete(c.prepare(scope,data),r);now+=300001;assert.equal(c.prepare(scope,data).data.reuse_receipt,undefined);
console.log('R262 source-aware residual verification and scoped extract receipt cache passed.');
