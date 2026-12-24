'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const staticDir=path.resolve(__dirname,'../backend/accounts/static/accounts');
const origin='https://campus.test',base=origin+'/app/pwa/r248/';
const types={'offline.html':'text/html','shell.css':'text/css','icon-192.png':'image/png','icon-512.png':'image/png'};
function response(url,body,status=200,type='text/html',marker='r248',redirected=false){
 const r=new Response(body,{status,headers:{'Content-Type':type,'X-CW-Public-Shell':marker}});
 Object.defineProperties(r,{url:{value:url},redirected:{value:redirected}});
 // Native Response clone cannot retain the custom synthetic URL; only the streaming bytes are used.
 return r;
}
function setup(){
 const calls=[],writes=[],deleted=[],handlers={},memory=new Map();let fail=false,override=null,claims=0;
 const caches={open:async key=>{if(!memory.has(key))memory.set(key,new Map());const store=memory.get(key);return {put:async (k,r)=>{writes.push(k);store.set(k,r);},match:async k=>{const o=store.get(k);if(!o)return;const r=o.clone();Object.defineProperties(r,{url:{value:o.url},redirected:{value:o.redirected}});return r;}};},keys:async()=>[...memory.keys()],delete:async key=>{deleted.push(key);return memory.delete(key);}};
 const fetch=async (req,opts)=>{const url=typeof req==='string'?req:req.url;calls.push({url,opts});if(fail)throw Error('offline');if(override)return override(url,opts);const name=url.slice(base.length);if(url.startsWith(base)&&types[name])return response(url,`public:${name}`,200,types[name]);return response(url,'PRIVATE AUTHENTICATED HTML',200,'text/html','');};
 const self={location:{origin},addEventListener:(type,fn)=>handlers[type]=fn,clients:{claim:async()=>{claims++;}}};
 vm.runInNewContext(fs.readFileSync(path.join(staticDir,'pwa_worker_r248.js'),'utf8'),{self,caches,fetch,URL,Map,Response,Error});
 const event=async name=>{let pending;handlers[name]({waitUntil:p=>{pending=p;}});return pending;};
 const nav=async (url,method='GET',mode='navigate')=>{let pending;handlers.fetch({request:{url,method,mode},respondWith:p=>{pending=p;}});return pending;};
 return {calls,writes,deleted,memory,event,nav,fail:v=>{fail=v;},override:fn=>{override=fn;},claims:()=>claims};
}
async function workerTests(){
 let x=setup();await x.event('install');assert.equal(x.writes.length,4);assert.deepEqual(new Set(x.writes),new Set(Object.keys(types).map(p=>base+p)));assert(x.calls.every(c=>c.opts.credentials==='omit'&&c.opts.redirect==='error'&&c.opts.cache==='no-store'));
 x.memory.set('unrelated-private-store',new Map());x.memory.set('cw-public-shell-r247',new Map());await x.event('activate');assert.deepEqual(x.deleted,['cw-public-shell-r247']);assert(x.memory.has('unrelated-private-store'));assert.equal(x.claims(),1);
 const privateUrl=origin+'/app/campus-ai/?private=synthetic';let r=await x.nav(privateUrl);assert.equal(await r.text(),'PRIVATE AUTHENTICATED HTML');assert.equal(x.writes.length,4);assert.equal(x.calls.at(-1).opts.cache,'no-store');assert(!('credentials' in x.calls.at(-1).opts));
 for(const args of [[privateUrl,'POST'],[origin+'/app/campus-ai/?status=1','GET','cors'],[origin+'/control/'],['https://outside.test/app/'],[origin+'/api/v1/','GET','cors'],[base+'icon-192.png?personal=1','GET','cors']])assert.equal(await x.nav(...args),undefined);
 for(const status of [401,403,429]){x.override(url=>response(url,'AUTHORITY',status,'text/plain',''));r=await x.nav(privateUrl);assert.equal(r.status,status);assert.equal(await r.text(),'AUTHORITY');}
 x.override(url=>response(url,'server unavailable',503,'text/plain',''));r=await x.nav(privateUrl);assert.equal(await r.text(),'public:offline.html');x.fail(true);r=await x.nav(origin+'/app/gigs/');assert.equal(await r.text(),'public:offline.html');assert.equal(x.writes.length,4);assert(!x.writes.includes(privateUrl));
 x.memory.clear();r=await x.nav(privateUrl);assert.equal(r.status,503);assert.match(await r.text(),/Reconnect to verify your account/);
 // Failed or misconfigured installation must not leave a partial new cache.
 for(const kind of ['wrongType','wrongMarker','redirect','oversize','denied']){x=setup();x.override(url=>{const type=types[url.slice(base.length)];if(!url.endsWith('icon-512.png'))return response(url,'public',200,type);return kind==='wrongType'?response(url,'bad',200,'text/html'):kind==='wrongMarker'?response(url,'bad',200,type,'private'):kind==='redirect'?response(url,'bad',200,type,'r248',true):kind==='oversize'?response(url,'x'.repeat(512*1024+1),200,type):response(url,'denied',403,type);});await assert.rejects(x.event('install'));assert(!x.memory.has('cw-public-shell-r248'));}
 console.log('PASS M44A public worker: fixed anonymous assets, scope/credentials, network-only private pages, no mutation/API caching, auth denial, outage, malformed/oversized install and bounded update cleanup.');
}
async function uiTests(){
 const nodes={},events={};let reg=[],prompt=0,estimate=0,prevent=0;const get=id=>nodes[id]??={textContent:'',hidden:false,addEventListener:(n,f)=>{nodes[id][n]=f;},closest:()=>null};
 const navigator={onLine:true,serviceWorker:{register:async (...args)=>{reg.push(args);}},storage:{estimate:async()=>{estimate++;return {quota:10485760,usage:2097152};}}};
 const window={isSecureContext:true,matchMedia:()=>({matches:false}),addEventListener:(n,f)=>events[n]=f};
 vm.runInNewContext(fs.readFileSync(path.join(staticDir,'pwa_ui_r248.js'),'utf8'),{document:{getElementById:get},navigator,window,Math,Number});
 assert.equal(reg.length,1);assert.equal(reg[0][0],'/app/pwa-worker.js');assert.equal(reg[0][1].scope,'/app/');assert.equal(get('cw-pwa-install').hidden,true);assert.match(get('cw-pwa-capabilities').textContent,/Encrypted storage is unavailable/);assert.match(get('cw-pwa-capabilities').textContent,/cross-tab/);assert.equal(estimate,0);
 events.beforeinstallprompt({preventDefault:()=>prevent++,prompt:async()=>prompt++,userChoice:Promise.resolve({outcome:'dismissed'})});assert.equal(prevent,1);assert.equal(get('cw-pwa-install').hidden,false);await get('cw-pwa-install').click();assert.equal(prompt,1);assert.equal(get('cw-pwa-install').hidden,true);await get('cw-pwa-install').click();assert.equal(prompt,1);
 navigator.onLine=false;events.offline();assert.match(get('cw-pwa-status').textContent,/already-authorized/);await get('cw-pwa-storage-check').click();assert.equal(estimate,1);assert.match(get('cw-pwa-storage-result').textContent,/8 MiB/);assert.match(get('cw-pwa-storage-result').textContent,/not a localStorage allocation guarantee/);
 navigator.standalone=true;events.appinstalled();assert.match(get('cw-pwa-status').textContent,/installed web app/);
 console.log('PASS M44A browser UI: feature detection, explicit single-use install prompt, offline guidance, standalone mode and on-demand storage estimate.');
}
(async()=>{await workerTests();await uiTests();})().catch(e=>{console.error(e);process.exitCode=1;});
