'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const rows=require('./fixtures/safe_visual_r323.json');
const {validate,render}=require('../backend/accounts/static/accounts/visual_preview_r182.js');
for(const row of rows)test(row.name,()=>{
 let calls=0;const doc={createElementNS(ns,name){calls++;assert.equal(ns,'http://www.w3.org/2000/svg');assert.ok(['svg','title','desc','rect','text','circle'].includes(name));return {name,children:[],attrs:{},append(el){this.children.push(el);},setAttribute(k,v){assert.ok(!k.startsWith('on')&&!['href','src','style'].includes(k));this.attrs[k]=v;}};}};
 if(!row.valid){assert.throws(()=>validate(row.spec));assert.throws(()=>render(row.spec,doc));assert.equal(calls,0);return;}
 assert.deepEqual(validate(row.spec),row.spec);const svg=render(row.spec,doc);assert.equal(svg.children.find(x=>x.name==='text').textContent,'𝑥² + α & β');assert.ok(calls>0);
});

test('lone UTF16 surrogates',()=>{for(const c of [0xd800,0xdc00]){const spec=JSON.parse(JSON.stringify(rows[0].spec));spec.objects[0].text=String.fromCharCode(c);assert.throws(()=>validate(spec));}});
