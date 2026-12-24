/* Public offline shell only. NEVER store a navigation, authenticated request,
   API response, account identifier, private material or mutation in CacheStorage. */
'use strict';
const PREFIX='cw-public-shell-', CACHE=PREFIX+'r248', BASE='/app/pwa/r248/';
const ASSETS=new Map([['offline.html','text/html'],['shell.css','text/css'],['icon-192.png','image/png'],['icon-512.png','image/png']].map(([p,t])=>[new URL(BASE+p,self.location.origin).href,t]));
const OFFLINE=new URL(BASE+'offline.html',self.location.origin).href;
function verified(response,url){return response&&response.ok&&response.status===200&&!response.redirected&&response.url===url&&response.headers.get('X-CW-Public-Shell')==='r248'&&(response.headers.get('Content-Type')||'').split(';')[0].trim()===ASSETS.get(url);}
async function publicAsset(url){
 const r=await fetch(url,{credentials:'omit',cache:'no-store',redirect:'error',mode:'same-origin'});
 if(!verified(r,url))throw Error('Public shell asset unavailable');
 // Bound the fixed public assets even if a deployment is misconfigured.
 const copy=r.clone(),reader=copy.body?.getReader();if(!reader)throw Error('Public shell streaming unavailable');
 let length=0;try{while(true){const {done,value}=await reader.read();if(done)break;length+=value.byteLength;if(length>512*1024){reader.cancel().catch(()=>{});r.body?.cancel().catch(()=>{});throw Error('Public shell asset too large');}}}finally{reader.releaseLock();}
 return r;
}
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 try{for(const url of ASSETS.keys())await cache.put(url,await publicAsset(url));}
 catch(e){await caches.delete(CACHE);throw e;}
 // No forced skipWaiting: let open workspaces finish using their existing version.
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const name of await caches.keys())if(name.startsWith(PREFIX)&&name!==CACHE)await caches.delete(name);
 await self.clients.claim();
})()));
async function readPublic(url){
 try{const r=await (await caches.open(CACHE)).match(url);if(verified(r,url))return r;}catch(_){}
 return publicAsset(url); // only public allowlist, no cache write at runtime
}
async function offline(){
 try{return await readPublic(OFFLINE);}catch(_){return new Response('Campus Walk is offline. Reconnect to verify your account. Saved encrypted records have not been cleared.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});}
}
self.addEventListener('fetch',event=>{
 const request=event.request;if(request.method!=='GET')return;
 const url=new URL(request.url);if(url.origin!==self.location.origin)return;
 if(ASSETS.has(url.href)){event.respondWith(readPublic(url.href));return;}
 // Only top-level navigations within /app/. Never intercept JSON/API fetches,
 // POSTs, external application links, or owner/admin traffic.
 if(request.mode!=='navigate'||!url.pathname.startsWith('/app/'))return;
 event.respondWith((async()=>{try{
   const r=await fetch(request,{cache:'no-store'});
   if([502,503,504].includes(r.status))return offline();
   return r; // 401/403/429/redirects remain authoritative, never replay private pages
 }catch(_){return offline();}})());
});
