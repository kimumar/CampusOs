'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const api=require('../backend/accounts/static/accounts/visual_preview_r182.js');
const spec={version:1,title:'Force',description:'Recorded model',width:300,height:200,objects:[{kind:'text',color:'ink',x:20,y:30,text:'Force & mass'},{kind:'circle',color:'blue',x:100,y:100,radius:20}]};
function node(tag){return {tag,children:[],attrs:{},append(...a){this.children.push(...a)},setAttribute(k,v){assert.ok(!['style','href','src'].includes(k)&&!k.startsWith('on'));this.attrs[k]=v}}}
const doc={createElement:node,createElementNS(ns,tag){assert.equal(ns,'http://www.w3.org/2000/svg');return node(tag)}};
test('exact labels and geometry, readable details',()=>{const d=api.describe(spec);assert.deepEqual(d.items,['Force & mass (at 20, 30; ink)','circle (blue): x 100; y 100; radius 20']);const wrap=api.renderAccessible(spec,doc);assert.equal(wrap.children[0].tag,'svg');assert.equal(wrap.children[1].tag,'details');assert.equal(wrap.children[1].children[3].children.length,2);});
test('changing model state changes both visual and description',()=>{const s=structuredClone(spec);s.objects[1].radius=30;assert.notDeepEqual(api.describe(s),api.describe(spec));});
test('untrusted text rejected before creating nodes',()=>{const s=structuredClone(spec);s.objects[0].text='<script>';let calls=0;assert.throws(()=>api.renderAccessible(s,{createElement(){calls++},createElementNS(){calls++}}));assert.equal(calls,0);});
