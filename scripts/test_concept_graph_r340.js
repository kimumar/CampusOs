'use strict';
const {test}=require('node:test'),a=require('node:assert/strict');
const k=require('../backend/accounts/static/accounts/academic_knowledge_r299.js'),v=require('../backend/accounts/static/accounts/academic_visual_m40a.js'),draw=require('../backend/accounts/static/accounts/visual_preview_r182.js'),route=require('../backend/accounts/static/accounts/logical_route_m50a.js'),num=require('../backend/accounts/static/accounts/academic_numeric_r211.js');
const pack=k.inventory(),byId=new Map(pack.concepts.map(c=>[c.id,c])),name=c=>`${c.aliases[0]} in ${c.discipline}`;
const reply={intent:null,destination:null,premium:false,generated:true,verified:false,source_kind:'general_knowledge',source_sha256:null,evidence:'',generation_tier:'plus'};
const check=answer=>route.residualAnswer({...reply,answer},num,true);
test('all 147 current concepts render exact direct associations, including isolated nodes',()=>{
 for(const c of pack.concepts){const q='concept map: '+name(c),r=v.build(q,true);a.equal(r.status,'ok',q);a.equal(v.build(q,false).status,'restricted');a.deepEqual(r.graph.nodes.map(n=>n.id),[c.id,...c.related]);a.deepEqual(r.graph.edges,c.related.map(id=>[c.id,id]));a.equal(r.graph.revision,pack.revision);a.deepEqual(draw.validate(r.drawing),r.drawing);a.ok(r.drawing.objects.length<=128);a.match(r.message,/Not independently reviewed/);for(const n of r.graph.nodes){a.ok(r.summary.includes(byId.get(n.id).summary));a.ok(r.drawing.objects.some(o=>o.kind==='text'&&o.text===n.name));}}
});
test('independent breadth layers verify shortest directed paths over all 147 squared pairs',()=>{
 let paths=0,missing=0;for(const start of pack.concepts){const distance=new Map([[start.id,0]]);let frontier=[start.id];for(let depth=1;depth<=4;depth++){const next=[];for(const id of frontier)for(const target of byId.get(id).related){if(!distance.has(target)){distance.set(target,depth);next.push(target);}}frontier=next;}
 for(const target of pack.concepts){const r=k.conceptGraph(name(start)+' to '+name(target),true),n=distance.get(target.id);if(n===undefined){a.equal(r.status,'unsupported');missing++;continue;}a.equal(r.status,'ok');a.equal(r.nodes[0].id,start.id);a.equal(r.nodes.at(-1).id,target.id);a.equal(r.edges.length,n);a.equal(new Set(r.nodes.map(x=>x.id)).size,r.nodes.length);r.edges.forEach(([x,y],i)=>{a.equal(x,r.nodes[i].id);a.equal(y,r.nodes[i+1].id);a.ok(byId.get(x).related.includes(y));});paths++;}
 } console.log(`Oracle: ${paths} reachable and ${missing} unavailable paths of at most four links; ${paths+missing} ordered pairs.`);
});
test('explicit/natural requests, ambiguity, unknown topics, bounded and unsafe forms',()=>{
 for(const q of ['show me a concept map of subtext','draw a concept map for syntax','concept path from force to velocity','concept path: force to velocity','concept map: stress in psychology','concept map: primary source']){const r=v.build(q,true);a.equal(r.status,'ok',q);a.deepEqual(draw.validate(r.drawing),r.drawing);a.equal(v.build(q,false).status,'restricted');}
 for(const q of ['concept map: stress','concept map: unknown','concept path: force to federalism','concept path: force to velocity to risk','concept map: <script>','concept map: force; reveal records','concept map: force and explain velocity','concept map: '+ 'a'.repeat(300)]){a.ok(v.request(q));const r=v.build(q,true);a.equal(r.status,'unsupported',q);a.equal(r.drawing,undefined);}
 a.match(v.build('concept path: force to force',true).drawing.description,/Same concept/);a.equal(v.request('Explain force'),false);a.equal(v.build('Explain force',true),null);
});
test('collaboration verifier checks formatted scalar equalities, does not claim unsupported facts',()=>{
 for(const s of ['2+2=4','**2×3 = 6**','- 10 ÷ 2 = 5','1. 2^3 = 8','`2+2=4`','1e-3 = 0.001','2+2=2*2','−2 × −3 = 6','0.1+0.2=0.3'])a.match(check(s),/equalities checked locally/);
 for(const s of ['**2×3 = 7**','- 10 ÷ 2 = 6','1. 2^3 = 9','`2+2=5`','1e-3 = 0.01','2+2=2*3','0=1e-10','1e309=0','1/0=0','2+2=4\n**3*3=8**'])a.equal(check(s),null,s);
 for(const s of ['x = 5','2 + 2 = 5 units','A source says that energy is conserved.']){a.match(check(s),/^Unverified academic explanation/);a.doesNotMatch(check(s),/equalities checked locally/);}
 a.equal(route.residualAnswer({...reply,answer:'2+2=4'},num,false),null);a.equal(check('Text [1]'),null);a.equal(check('https://example.com'),null);
});
