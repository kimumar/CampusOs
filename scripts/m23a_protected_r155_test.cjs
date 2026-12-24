const vm=require('vm'),fs=require('fs'),assert=require('assert/strict');
const root=__dirname+'/../backend/accounts/static/accounts/';
const code=n=>fs.readFileSync(root+n,'utf8');
let count=0;
function advisory({protectedRound=true,allowed=false,crypto=true}={}){
 const doc={},win={},requests=[];let prevented=0,now=2000;
 const panel={contains:t=>t==='inside'}, form={elements:{namedItem:()=>({value:'fixture'})}};
 const document={getElementById:()=>({dataset:{protected:String(protectedRound),clipboardAllowed:String(allowed)},closest:()=>panel}),querySelector:()=>({form}),addEventListener:(k,f)=>doc[k]=f,body:'body'};
 const context={document,window:{addEventListener:(k,f)=>win[k]=f},performance:{now:()=>now},location:{pathname:'/attempt'},URLSearchParams,Uint8Array,fetch:(url,args)=>{requests.push(args);return Promise.resolve({ok:true})}};
 if(crypto)context.crypto={getRandomValues:a=>a.fill(4)};
 vm.runInNewContext(code('integrity_advisory_r153.js'),context);
 return {doc,win,requests,fire(kind,target='inside'){now+=1600;doc[kind]?.({target,preventDefault(){prevented++},get clipboardData(){throw Error('clipboard contents accessed')}});},get prevented(){return prevented}};
}
(async()=>{
 let a=advisory();a.fire('paste');a.fire('copy');a.fire('cut','outside');assert.equal(a.prevented,2);assert.equal(a.requests.length,2);assert.equal(a.requests[0].body.get('event'),'paste_attempt');count++;
 a=advisory({allowed:true});a.fire('paste');assert.equal(a.prevented,0);assert.equal(a.requests.length,1);count++;
 a=advisory({protectedRound:false});a.fire('copy');assert.equal(a.prevented,0);assert.equal(a.requests.length,0);count++;
 a=advisory({crypto:false});a.fire('paste');assert.equal(a.prevented,1);assert.equal(a.requests.length,0);count++;
 a=advisory();for(let i=0;i<40;i++)a.fire('paste');assert.equal(a.requests.length,32);a.win['cw-private-invalidated']();a.fire('paste');assert.equal(a.requests.length,32);count++;
 function guard(){let state=false,online=true,fail=false,requests=[],listeners={},clears=0;const workspace={replaceChildren(){clears++},textContent:''};const document={getElementById:k=>k==='cw-revision'?{}:null,querySelector:()=>workspace};const window={addEventListener:(k,f)=>listeners[k]=f,dispatchEvent:e=>listeners[e.type]?.(e)};const navigator={get onLine(){return online}};class Event{constructor(type){this.type=type}};vm.runInNewContext(code('protected_study_r155.js'),{document,window,navigator,location:{pathname:'/revision'},Event,fetch:async(url,args)=>{requests.push(args);return {ok:!fail,json:async()=>({protected:state})}}});return {check:()=>window.cwCheckStudyAccessR155(),requests,set(v){state=v},offline(){online=false},fail(){fail=true},invalidate(){listeners.storage({key:'cw.protected.assessment.r155'})},get clears(){return clears}};}
 let g=guard();await g.check();assert.equal(g.requests[0].cache,'no-store');g.set(true);await assert.rejects(g.check(),/held/);assert.equal(g.clears,1);g.offline();await assert.rejects(g.check(),/changed/);count++;
 g=guard();g.fail();await assert.rejects(g.check(),/Unable to verify/);count++;
 g=guard();g.invalidate();await assert.rejects(g.check(),/changed/);assert.equal(g.requests.length,0);count++;
 g=guard();g.offline();await g.check();assert.equal(g.requests.length,0);count++;
 console.log(`${count} protected-only clipboard/admission/invalidations passed`);
})().catch(e=>{console.error(e);process.exit(1)});
