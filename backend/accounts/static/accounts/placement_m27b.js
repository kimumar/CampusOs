/* One stable optional creative per overview; never poll or replace it. */
(()=>{
  'use strict';
  const card=document.querySelector('[data-m27b-view]');if(!card)return;
  const form=card.querySelector('form'),videoButton=card.querySelector('[data-m27b-video]');
  let sent=false,dead=false,observer=null;
  const live=()=>!dead&&card.isConnected&&navigator.onLine&&document.visibilityState==='visible';
  function clear(){if(dead)return;dead=true;observer?.disconnect();
    const player=card.querySelector('video');if(player){player.pause();player.removeAttribute('src');player.load();}
    for(const img of card.querySelectorAll('[data-m27b-image]'))img.removeAttribute('src');
    (card.closest('[data-cw-placement-overview]')||card).remove();
  }
  function mediaPath(raw){try{const u=new URL(raw,location.href);return u.origin===location.origin&&u.pathname.startsWith('/commercial/served/')&&!u.search&&!u.hash?u.href:null;}catch(_){return null;}}
  async function verify(){if(!live()||typeof window.cwVerifyEntitlementR200!=='function')throw Error('Access unavailable');await window.cwVerifyEntitlementR200(true);if(!live())throw Error('Access changed');}
  for(const event of ['cw-live-entitlement-expired','cw-private-invalidated','offline','pagehide'])window.addEventListener(event,clear,{once:true});
  window.addEventListener('pageshow',event=>{if(event.persisted)clear();});
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState!=='visible')clear();});
  if(videoButton)videoButton.addEventListener('click',async()=>{
    const player=card.querySelector('video');if(!player||!live())return;
    videoButton.disabled=true;
    try{await verify();const src=mediaPath(videoButton.dataset.m27bVideo);if(!src)throw Error('Invalid creative');player.src=src;player.hidden=false;videoButton.hidden=true;player.load();}
    catch(_){clear();}finally{videoButton.disabled=false;}
  });
  // Server-side form handlers still enforce current placement context and token.
  for(const actionForm of card.querySelectorAll('form')){
    let approved=false,busy=false;
    actionForm.addEventListener('submit',async event=>{
      if(approved){approved=false;return;}
      event.preventDefault();if(busy||!live())return;
      busy=true;const submitter=event.submitter;
      try{await verify();if(!live())return;approved=true;actionForm.requestSubmit(submitter||undefined);}
      catch(_){clear();}finally{approved=false;busy=false;}
    });
  }
  if(!window.IntersectionObserver||!form){clear();return;}
  observer=new IntersectionObserver(async entries=>{
    if(sent||!live()||!entries.some(e=>e.isIntersecting&&e.intersectionRatio>=.5))return;
    sent=true;observer.disconnect();
    try{
      // The existing impression endpoint atomically rechecks authorization and placement.
      const data=new FormData(form);data.set('action',card.dataset.m27cInternal==='yes'?'internal_impression':'impression');
      const response=await fetch(form.action||location.href,{method:'POST',body:data,credentials:'same-origin',redirect:'error',cache:'no-store'});
      if(!response.ok||!live())throw Error('Placement unavailable');
      const result=await response.json();if(result.recorded!==true||!live())throw Error('Placement changed');
      for(const img of card.querySelectorAll('[data-m27b-image]')){const src=mediaPath(img.dataset.m27bImage);if(src){img.src=src;img.hidden=false;}}
    }catch(_){clear();}
  },{threshold:.5});observer.observe(card);
})();
