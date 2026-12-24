/* Advisory clock only: no storage, polling, automatic submission or trusted client time. */
(() => {
  'use strict';
  const clock=document.getElementById('cw-assessment-clock');
  const button=document.getElementById('cw-timed-submit');
  if(!clock||!button)return;
  const remaining=Date.parse(clock.dataset.deadline)-Date.parse(clock.dataset.server);
  const origin=performance.now();let handle=null;
  function update(){
    const seconds=Math.max(0,Math.floor((remaining-(performance.now()-origin))/1000));
    if(!Number.isFinite(seconds)||seconds===0){clock.textContent='Time may have expired. Reopen the assessment to check server status.';button.disabled=true;return;}
    clock.textContent=`Approximate remaining time: ${Math.floor(seconds/60)}m ${seconds%60}s. Server deadline controls.`;
    handle=setTimeout(update,1000);
  }
  window.addEventListener('cw-private-invalidated',()=>{if(handle!==null)clearTimeout(handle);button.disabled=true;});
  update();
})();
