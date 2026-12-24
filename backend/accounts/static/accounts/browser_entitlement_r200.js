/* One same-origin access witness. Event-driven checks; no interval, no private
   persistence, no service worker and no paid inference. The server still
   authorizes every feature. A short display lease only masks existing online
   content until an explicit recheck; it never grants offline Premium access. */
(() => {
  'use strict';
  const script=document.currentScript, workspace=document.querySelector('[data-private-workspace]');
  if(!script || !workspace || !script.dataset.token)return;
  const token=script.dataset.token, endpoint=script.dataset.check, mode=script.dataset.mode;
  const LEASE=120000; // display freshness, not a subscription or offline grant
  let pending=null, invalid=false, timer=null, expiryTimer=null, last=0, shield=null;
  const expiry=Number(script.dataset.expiry)||0;
  const invalidateEvent=()=>window.dispatchEvent(new Event('cw-live-entitlement-expired'));
  function hide() {
    if(invalid)return;
    invalidateEvent();
    if(mode!=='online')return; // preserve local-only notes/history and active timed work
    workspace.hidden=true; workspace.inert=true;
    if(!shield){
      shield=document.createElement('section');shield.className='panel';shield.setAttribute('role','status');
      const p=document.createElement('p');p.textContent='Recheck current account access to continue.';
      const b=document.createElement('button');b.type='button';b.textContent='Recheck access';
      b.addEventListener('click',()=>{verify(true).catch(()=>{p.textContent='Access could not be checked. Connect and try again.';});});
      shield.append(p,b);workspace.after(shield);
    }
    shield.hidden=false;
  }
  function stop(){if(timer!==null)clearTimeout(timer);if(expiryTimer!==null)clearTimeout(expiryTimer);timer=expiryTimer=null;}
  function invalidate(){
    if(invalid)return;invalid=true;stop();
    window.dispatchEvent(new Event('cw-private-invalidated'));
    workspace.replaceChildren();workspace.hidden=false;workspace.inert=false;
    if(shield)shield.hidden=true;
    const p=document.createElement('p');p.textContent='Account or access changed. Reopen online to continue.';
    const a=document.createElement('a');a.href=location.pathname+location.search;a.textContent='Reopen workspace';
    workspace.append(p,a);
  }
  function schedule(){
    if(timer!==null)clearTimeout(timer);
    if(mode==='ordinary'||mode==='assessment')return;
    // A one-shot local mask, not a network polling loop.
    timer=setTimeout(hide,LEASE);
  }
  function expired(){
    if(mode==='local'){invalidateEvent();return;} // owned offline data has its existing independent grant
    if(mode==='assessment'){invalidateEvent();return;} // preserve committed answers; submit is server checked
    hide();
  }
  function scheduleExpiry(){
    if(!expiry)return;
    const remaining=expiry-Date.now();
    if(remaining<=0){expired();return;}
    expiryTimer=setTimeout(()=>{if(Date.now()>=expiry)expired();else scheduleExpiry();},Math.min(remaining,2147483647));
  }
  async function verify(force=false){
    if(invalid||!workspace.isConnected)throw Error('Workspace access changed.');
    if(!navigator.onLine){hide();throw Error('Connect to verify current access.');}
    if(!force&&last&&Date.now()>=last&&Date.now()-last<1500&&(!expiry||Date.now()<expiry))return true;
    if(pending)return pending;
    pending=(async()=>{
      try{
        const response=await fetch(endpoint,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'manual',headers:{Accept:'application/json'}});
        if(response.type==='opaqueredirect'||response.redirected||response.status===401||response.status===403){invalidate();throw Error('Account access changed.');}
        if(!response.ok)throw Error('Unable to check current access.');
        const result=await response.json();
        if(invalid||!workspace.isConnected)throw Error('Workspace changed.');
        if(result.token!==token||result.expiry_ms!==expiry||(expiry&&Date.now()>=expiry)){invalidate();throw Error('Account or access changed.');}
        last=Date.now();if(shield)shield.hidden=true;workspace.hidden=false;workspace.inert=false;schedule();return true;
      }catch(e){hide();throw e;}finally{pending=null;}
    })();
    return pending;
  }
  window.cwVerifyEntitlementR200=verify;
  window.addEventListener('cw-private-invalidated',()=>{invalid=true;stop();if(shield)shield.hidden=true;});
  window.addEventListener('pagehide',()=>{invalid=true;stop();});
  window.addEventListener('offline',()=>{last=0;hide();});
  window.addEventListener('online',()=>{if(document.visibilityState==='visible'&&!invalid)verify(true).catch(()=>{});});
  window.addEventListener('focus',()=>{if(document.visibilityState==='visible'&&!invalid&&navigator.onLine)verify().catch(()=>{});});
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState==='hidden'){last=0;invalidateEvent();}
    else if(!invalid&&navigator.onLine)verify(true).catch(()=>{});
  });
  // External application links must be revalidated before navigation. No raw
  // link is sent to the server; known internal destinations have server gates.
  workspace.addEventListener('click',event=>{
    if(mode!=='online'||event.defaultPrevented||typeof event.target?.closest!=='function')return;
    const link=event.target.closest('a[href]');if(!link)return;
    let target;try{target=new URL(link.href,location.href);}catch(_){return;}
    if(target.origin===location.origin||target.protocol!=='https:')return;
    event.preventDefault();verify(true).then(()=>{if(!invalid&&link.isConnected)location.assign(target.href);}).catch(()=>{});
  });
  schedule();scheduleExpiry();
})();
