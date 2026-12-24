// On-demand protected study admission; no polling or private data storage.
(() => {
  'use strict';
  // No cross-device surveillance. A local assessment start invalidates other
  // answer workspaces, and connected actions recheck the server without polling.
  const answerWorkspace = Boolean(document.getElementById('cw-circles') || document.getElementById('cw-material') || document.getElementById('cw-revision') || document.getElementById('cw-practice-evidence') || document.getElementById('cw-planning-r156') || document.getElementById('cw-home-progress-r251') || document.getElementById('cw-generation-r158') || document.getElementById('cw-chat-r161') || (location.pathname || '').startsWith('/app/academic/practice/'));
  const workspace=document.querySelector('[data-private-workspace]');
  let cleared=false;
  window.addEventListener('cw-private-invalidated',()=>{cleared=true;});
  const protectedClock = document.getElementById('cw-assessment-clock');
  let protectedChannel;
  const protectedSignal = 'cw.protected.assessment.r155';
  function protectedInvalidate() {
    if (answerWorkspace) { cleared=true; window.dispatchEvent(new Event('cw-private-invalidated')); workspace.replaceChildren(); workspace.textContent='Study assistance is held during protected competition. Reopen online after the window ends.'; }
  }
  if (answerWorkspace || protectedClock?.dataset.protected === 'true') {
    try { protectedChannel = new BroadcastChannel(protectedSignal); protectedChannel.onmessage=protectedInvalidate; } catch (_) {}
    window.addEventListener('storage', e=>{if(e.key===protectedSignal)protectedInvalidate();});
  }
  if (protectedClock?.dataset.protected === 'true') {
    if(protectedChannel)protectedChannel.postMessage('started');
    try { localStorage.setItem(protectedSignal,'started'); localStorage.removeItem(protectedSignal); } catch (_) {}
  }
  window.cwCheckStudyAccessR155 = async function() {
    if(cleared)throw Error('Workspace access changed. Reopen online.');
    if(!navigator.onLine)return; // Existing private offline functionality is not remotely controllable.
    if(typeof window.cwVerifyEntitlementR200==='function')await window.cwVerifyEntitlementR200(true);
    const response=await fetch('/app/academic/assessment-access/',{credentials:'same-origin',cache:'no-store',redirect:'error'});
    if(!response.ok)throw Error('Unable to verify current study access. Reopen online.');
    const state=await response.json();
    if(state.protected!==false){protectedInvalidate();throw Error('Study assistance held during protected competition.');}
    if(cleared)throw Error('Workspace access changed.');
  };
})();
