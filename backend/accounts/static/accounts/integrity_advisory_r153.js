// Protected rounds only. No clipboard contents, client timestamps or other-app data.
(() => {
  'use strict';
  const clock=document.getElementById('cw-assessment-clock');
  if(!clock||clock.dataset.protected!=='true')return;
  const form=document.querySelector('form input[name="attempt"]')?.form;
  if(!form)return;
  const csrf=form.elements.namedItem('csrfmiddlewaretoken')?.value;
  const marker=form.elements.namedItem('account_marker')?.value;
  const attempt=form.elements.namedItem('attempt')?.value;
  if(!csrf||!marker||!attempt)return;
  let stopped=false, sent=0, last=-10000;
  const report=kind=>{
    if(!globalThis.crypto?.getRandomValues||stopped||sent>=32||performance.now()-last<1500)return;
    last=performance.now();sent++;
    const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
    const data=new URLSearchParams({action:'integrity_event',csrfmiddlewaretoken:csrf,account_marker:marker,attempt,event:kind,event_id:id});
    fetch(location.pathname,{method:'POST',credentials:'same-origin',body:data,keepalive:true,cache:'no-store'}).catch(()=>{});
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)report('hidden');});
  window.addEventListener('blur',()=>report('blur'));
  let wasFullscreen=Boolean(document.fullscreenElement);
  document.addEventListener('fullscreenchange',()=>{const current=Boolean(document.fullscreenElement);if(wasFullscreen&&!current)report('fullscreen_exit');wasFullscreen=current;});
  // Restrict only assessment content; preserve accessibility and other browser UI.
  const clipboardAllowed=clock.dataset.clipboardAllowed==='true';
  const assessmentPanel=clock.closest('section')||form;
  for(const kind of ['copy','paste','cut'])document.addEventListener(kind,e=>{if(!assessmentPanel.contains(e.target)&&e.target!==document.body)return;report(kind==='paste'?'paste_attempt':'copy_attempt');if(!clipboardAllowed)e.preventDefault();});
  window.addEventListener('cw-private-invalidated',()=>{stopped=true;});
})();
