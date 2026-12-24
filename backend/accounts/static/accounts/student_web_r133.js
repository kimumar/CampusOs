/* Bounded browser state: no credentials, account identity, jobs, or premium data
   stored in localStorage, sessionStorage, IndexedDB, or CacheStorage. The only
   shared value is a constant, non-sensitive event key. No background polling. */
(() => {
  'use strict';
  // Explicit deletion-only metadata transport. The local notes and revision
  // modules never perform arbitrary network writes or send academic records.
  window.CWPrivateDeletionTransport=async (url,csrf,marker,data,guard)=>{
    guard();const endpoint=new URL(url,location.href);
    if(endpoint.origin!==location.origin||!endpoint.pathname.endsWith('/student/private-deletion-sync/')||endpoint.search||endpoint.hash||typeof csrf!=='string'||!csrf||typeof marker!=='string'||!/^[0-9a-f]{64}$/.test(marker))throw Error('Invalid deletion synchronization authority');
    const base=['slot','action','consent','expected_owner'];
    if(!data||data.slot!=='private_deletion_r273'||data.consent!==true||!['pull','push'].includes(data.action)||! /^[a-f0-9-]{36}$/i.test(data.expected_owner))throw Error('Explicit account deletion consent required');
    const keys=data.action==='push'?[...base,'value','expected_revision','expected_digest']:base;
    if(Object.keys(data).length!==keys.length||Object.keys(data).some(k=>!keys.includes(k)))throw Error('Unexpected deletion metadata');
    if(data.action==='push'){
      const v=data.value;if(!v||Object.keys(v).some(k=>!['record_digests','clear_id'].includes(k))||!Array.isArray(v.record_digests)||v.record_digests.length>900||new Set(v.record_digests).size!==v.record_digests.length||v.record_digests.some(x=>typeof x!=='string'||! /^[0-9a-f]{64}$/.test(x))||v.clear_id!==undefined&&! /^[a-f0-9-]{36}$/i.test(v.clear_id)||!Number.isSafeInteger(data.expected_revision)||data.expected_revision<0||data.expected_revision===0&&data.expected_digest!==null||data.expected_revision>0&&! /^[0-9a-f]{64}$/.test(data.expected_digest))throw Error('Invalid bounded deletion metadata');
    }
    const response=await window.fetch(endpoint.href,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json','X-CSRFToken':csrf,'X-CW-Account-Marker':marker},body:JSON.stringify(data)});guard();if(!response.ok)throw Error('Account deletion synchronization unavailable');const result=await response.json();guard();return result;
  };
  const signal = 'cw.student.session.r133';
  const script = document.currentScript;
  const workspace = document.querySelector('[data-private-workspace]');
  const material = typeof document.getElementById === 'function' ? document.getElementById('cw-material') : null;
  const chat = typeof document.getElementById === 'function' ? document.getElementById('cw-chat-r161') : null;
  // Ephemeral, device-side comparison of already authorized skill evidence.
  // No storage, request, form name, or automatic application.
  const careerSkills = typeof document.getElementById === 'function' ? document.getElementById('cw-local-career-skills') : null;
  const careerSummary = typeof document.getElementById === 'function' ? document.getElementById('cw-local-career-summary') : null;
  if (careerSkills && careerSummary) {
    const required = Array.from(careerSkills.querySelectorAll('input[data-career-skill-level="required"]')).slice(0,40);
    const update = () => {careerSummary.textContent = required.length ? `${required.filter(item=>item.checked).length}/${required.length} recorded required skills self-confirmed. Review all employer criteria.` : 'No explicit required skill evidence recorded; check the original listing.';};
    careerSkills.addEventListener('change', update);update();
  }
  let cleared = false;
  let reloading = false;
  function purgeRecovery() {
    try { for (let i=localStorage.length-1;i>=0;i--) { const key=localStorage.key(i); if(key && key.startsWith('cw.recovery.r138.')) localStorage.removeItem(key); } } catch (_) {}
  }
  function clearPrivate() {
    if (!workspace || cleared) return;
    cleared = true;
    if (typeof window.dispatchEvent === 'function') window.dispatchEvent(new Event('cw-private-invalidated'));
    workspace.replaceChildren();
    const message = document.createElement('p');
    message.textContent = 'Rechecking your account…';
    workspace.appendChild(message);
  }
  function refresh() {
    if (!workspace) return;
    clearPrivate();
    if (document.visibilityState === 'visible') {
      if (navigator.onLine) { if (!reloading) { reloading = true; if (typeof location.replace === 'function') location.replace(location.pathname + location.search); else location.reload(); } }
      else workspace.textContent = 'Connect to the internet and reload to verify access.';
    }
  }
  let channel;
  try { channel = new BroadcastChannel(signal); channel.onmessage = () => { purgeRecovery(); refresh(); }; } catch (_) {}
  window.addEventListener('storage', event => { if (event.key === signal) { purgeRecovery(); refresh(); } });
  if (script && script.dataset.accountEvent === 'changed') {
    purgeRecovery();
    if (channel) channel.postMessage('changed');
    // Ephemeral sentinel, never user/credential/content data; immediately remove.
    try { localStorage.setItem(signal, 'changed'); localStorage.removeItem(signal); } catch (_) {}
  }
  if (!workspace) return;
  window.addEventListener('pagehide', clearPrivate);
  window.addEventListener('pageshow', event => { if (event.persisted) refresh(); });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      if (material && !cleared) window.dispatchEvent(new Event('cw-local-notes-lock'));
      else clearPrivate();
    } else if (cleared || (material && navigator.onLine)) refresh();
  });
  window.addEventListener('offline', () => {
    // Only the already-open, bounded, local-only notes workspace may continue.
    // Account switch, pagehide, visibility and expiry still invalidate it.
    if (!material && !chat) refresh();
  });
  window.addEventListener('online', () => { if (cleared || material) refresh(); });
})();
