'use strict';
const assert=require('node:assert/strict');
const {validate,render}=require('../backend/accounts/static/accounts/visual_preview_r182.js');
const local=require('../backend/accounts/static/accounts/academic_visual_m40a.js');
const fixture=require('./fixtures/academic_diagram_m40b.json');
const doc={createElementNS(ns,name){assert.equal(ns,'http://www.w3.org/2000/svg');return {name,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v},append(child){this.children.push(child)}}}};
for(const row of fixture.vectors){if(row.valid){assert.deepEqual(validate(row.canonical),row.canonical,row.name);if(row.raw.version===1)assert.deepEqual(validate(row.raw),row.canonical,row.name);const svg=render(row.canonical,doc);assert.match(svg.attrs['aria-label'],/\S/);assert(svg.children.some(x=>x.name==='desc'&&x.textContent===row.canonical.description));assert(svg.children.every(x=>['title','desc','rect','line','text','circle','ellipse','polyline','polygon'].includes(x.name)));}else if(row.raw.version===1)assert.throws(()=>validate(row.raw),row.name);else assert.throws(()=>validate(row.raw),'Client accepts canonical payloads only');}
for(const row of fixture.commands){assert(local.request(row.q));assert.equal(local.build(row.q,false).status,'restricted');const result=local.build(row.q,true);assert.equal(result.status,row.valid?'ok':'unsupported',row.q);if(row.valid){const d=validate(result.drawing);assert.equal(d.objects.filter(o=>o.kind==='line').length,(row.q.split('>').length-1)*3);assert.equal(d.description,result.summary);assert.deepEqual(validate(d),d);assert(render(d,doc).children.some(x=>x.name==='desc'));}else assert(!result.drawing);}
console.log('PASS M40B: canonical schema, arrow expansion, accessible typed DOM, local commands and tier denial.');
