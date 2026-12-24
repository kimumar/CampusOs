// Synthetic browser fixture. No network, user data or payment actions.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('backend/accounts/templates/accounts/policy_refresh_m09_r33.html','utf8').split('<script>')[1].split('</script>')[0];
const a='a'.repeat(64),b='b'.repeat(64);
async function scenario({token=a,dirty=false,post=false,offline=false,hidden=false,submit=false,afterToken=null}={}) {
 let navigations=0,fetches=0,interval,submissions=0;
 const handlers={};
 const panel={dataset:{revision:a,postResponse:post?'yes':'no',url:'/policy-revision/'},hidden:true,querySelector:()=>({addEventListener(){}})};
 const doc={hidden:true,getElementById:()=>panel,addEventListener:(name,fn)=>{handlers[name]=fn}};
 vm.runInNewContext(source,{document:doc,window:{addEventListener(){}},location:{href:'/billing/',replace(){navigations++}},
  fetch:async()=>{fetches++;if(offline)throw Error('offline');return {ok:true,json:async()=>({revision:token})}},
  AbortController,setTimeout:()=>1,clearTimeout(){},setInterval:fn=>{interval=fn}});
 if(dirty)handlers.input({target:{closest:()=>true}});
 doc.hidden=hidden;await interval();
 if(submit){
   if(afterToken)token=afterToken;
   const form={isConnected:true,requestSubmit(btn){assert.equal(btn,button);const e=event();handlers.submit(e);if(!e.defaultPrevented)submissions++;}};
   const button={isConnected:true,disabled:false,form};
   function event(){return {target:form,submitter:button,defaultPrevented:false,preventDefault(){this.defaultPrevented=true;},stopImmediatePropagation(){}};}
   const e=event();handlers.submit(e);assert.equal(e.defaultPrevented,true);
   await new Promise(resolve=>setImmediate(resolve));
 }
 return {navigations,fetches,warning:!panel.hidden,submissions};
}
(async()=>{
 assert.deepEqual(await scenario(),{navigations:0,fetches:1,warning:false,submissions:0});
 assert.deepEqual(await scenario({token:b}),{navigations:1,fetches:1,warning:true,submissions:0});
 assert.deepEqual(await scenario({token:b,dirty:true}),{navigations:0,fetches:1,warning:true,submissions:0});
 assert.deepEqual(await scenario({token:b,post:true}),{navigations:0,fetches:1,warning:true,submissions:0});
 assert.deepEqual(await scenario({offline:true}),{navigations:0,fetches:1,warning:true,submissions:0});
 assert.deepEqual(await scenario({hidden:true}),{navigations:0,fetches:0,warning:false,submissions:0});
 assert.deepEqual(await scenario({submit:true}),{navigations:0,fetches:2,warning:false,submissions:1});
 assert.deepEqual(await scenario({submit:true,afterToken:b}),{navigations:0,fetches:2,warning:true,submissions:0});
 assert.deepEqual(await scenario({submit:true,offline:true}),{navigations:0,fetches:2,warning:true,submissions:0});
 console.log('9 browser policy invalidation scenarios passed');
})().catch(e=>{console.error(e);process.exitCode=1});
