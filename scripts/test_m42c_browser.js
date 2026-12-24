'use strict';
// Exercise the actual existing browser workspace script with a synthetic DOM.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const file=require('path').join(__dirname,'../backend/accounts/static/accounts/student_web_r133.js');
let changes={},events={},docEvents={},writes=0,cleared=0;
const required=[{checked:false},{checked:false}];
const fieldset={querySelectorAll(q){assert.equal(q,'input[data-career-skill-level="required"]');return required;},addEventListener(k,fn){changes[k]=fn;}};
const summary={textContent:''}, workspace={replaceChildren(){cleared++;},appendChild(){},textContent:''};
const document={currentScript:{dataset:{}},visibilityState:'visible',getElementById(id){return id==='cw-local-career-skills'?fieldset:id==='cw-local-career-summary'?summary:null;},querySelector(){return workspace;},createElement(){return {};},addEventListener(k,v){docEvents[k]=v;}};
vm.runInNewContext(fs.readFileSync(file,'utf8'),{document,window:{addEventListener(k,v){events[k]=v;}},navigator:{onLine:true},location:{reload(){}},localStorage:{setItem(){writes++;},removeItem(){writes++;},length:0},fetch(){throw Error('No network allowed for local skill comparison');}});
assert.match(summary.textContent,/0\/2 recorded required skills/);required[0].checked=true;changes.change();assert.match(summary.textContent,/1\/2 recorded required skills/);required[1].checked=true;changes.change();assert.match(summary.textContent,/2\/2 recorded required skills/);assert.equal(writes,0);document.visibilityState='hidden';docEvents.visibilitychange();assert.equal(cleared,1);
console.log('M42C browser: local evidence comparison, no persistence/network, workspace invalidation PASS');
