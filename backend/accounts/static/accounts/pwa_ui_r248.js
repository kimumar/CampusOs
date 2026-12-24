/* Capability/install guidance only; no new identity, private cache or telemetry. */
(()=>{'use strict';
 const status=document.getElementById('cw-pwa-status'),install=document.getElementById('cw-pwa-install'),guide=document.getElementById('cw-pwa-guide');
 if(!status||!install||!guide)return;
 let pending=null;
 const standalone=()=>window.matchMedia?.('(display-mode: standalone)').matches===true||navigator.standalone===true;
 function display(){
  install.hidden=!pending||standalone();
  status.textContent=standalone()?'Running as an installed web app.':!window.isSecureContext?'Secure HTTPS is required for installation and private local tools.':navigator.onLine?'Installation depends on your browser. Online features verify your account.':'Offline: only already-authorized local tools may remain available; reconnect to reopen.';
  guide.textContent=standalone()?'You can use the existing navigation.':'To install, use Install app or Add to Home Screen in your browser menu. On iPhone/iPad use Safari Share → Add to Home Screen if available.';
 }
 window.addEventListener('beforeinstallprompt',event=>{event.preventDefault();pending=event;display();const panel=install.closest?.('details');if(panel)panel.open=true;});
 window.addEventListener('appinstalled',()=>{pending=null;display();});
 window.addEventListener('online',display);window.addEventListener('offline',display);
 install.addEventListener('click',async()=>{const e=pending;if(!e)return;pending=null;install.hidden=true;try{await e.prompt();await e.userChoice;}catch(_){}display();});
 display();
 if(window.isSecureContext&&navigator.serviceWorker){
  navigator.serviceWorker.register('/app/pwa-worker.js',{scope:'/app/',updateViaCache:'none'}).catch(()=>{status.textContent='Installation support unavailable. Continue in your browser; existing local records are unaffected.';});
 }
 const limits=document.getElementById('cw-pwa-capabilities');
 if(limits){
  const caps=[];
  if(!window.crypto?.subtle)caps.push('Encrypted storage is unavailable on this browser; use a compatible secure browser.');
  if(!navigator.locks)caps.push('Safe cross-tab writes may be unavailable. Existing readable encrypted history can be viewed; do not use an unsafe storage fallback.');
  if(!window.ReadableStream)caps.push('Streaming may be unavailable; the verified completed-response path is used where supported.');
  if(!navigator.serviceWorker)caps.push('Offline launch shell is not supported; use the ordinary web workspace.');
  limits.textContent=caps.join(' ');
 }
 const storage=document.getElementById('cw-pwa-storage-check'),result=document.getElementById('cw-pwa-storage-result');
 if(storage&&result)storage.addEventListener('click',async()=>{
  if(!navigator.storage?.estimate){result.textContent='Browser storage estimate unavailable. Saved records are not removed.';return;}
  try{const x=await navigator.storage.estimate();if(!Number.isFinite(x.quota)||!Number.isFinite(x.usage)||x.quota<0||x.usage<0)throw Error();
   result.textContent=`Approximate origin storage remaining: ${Math.max(0,Math.floor((x.quota-x.usage)/1048576))} MiB. This is not a localStorage allocation guarantee. Keep the existing product limits; export before deleting anything.`;
  }catch(_){result.textContent='Storage estimate unavailable. Existing records are not removed.';}
 });
})();
