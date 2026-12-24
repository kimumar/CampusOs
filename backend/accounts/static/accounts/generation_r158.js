/* Opt-in, ephemeral excerpt generation. No private persistence or automatic retries. */
(() => {
  'use strict';
  const root=document.getElementById('cw-generation-r158'),form=document.getElementById('cw-generation-form');
  if(!root||!form)return;
  const excerpt=document.getElementById('cw-generation-excerpt'),question=document.getElementById('cw-generation-question'),mode=document.getElementById('cw-generation-mode'),consent=document.getElementById('cw-generation-consent'),status=document.getElementById('cw-generation-status'),result=document.getElementById('cw-generation-result'),submit=form.querySelector('[type=submit]');
  let revision=0, pending=null, requestId=null, requestFingerprint=null;
  const reuse=window.CWStudyReuseM35B?.create();
  function invalidate(){revision++;if(pending)pending.abort();pending=null;result.replaceChildren();status.textContent='';submit.disabled=false;}
  function clear(){invalidate();reuse?.clear();requestId=null;requestFingerprint=null;excerpt.value='';question.value='';consent.checked=false;}
  for(const input of [excerpt,question,mode,consent])input.addEventListener('input',()=>{if(input!==consent)consent.checked=false;invalidate();});
  document.getElementById('cw-generation-clear').addEventListener('click',clear);
  window.addEventListener('cw-private-invalidated',clear);window.addEventListener('cw-live-entitlement-expired',clear);window.addEventListener('offline',clear);window.addEventListener('pagehide',clear);
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')clear();});
  form.addEventListener('submit',async e=>{
    e.preventDefault();if(pending||!consent.checked||!navigator.onLine)return;
    const controller=new AbortController();pending=controller;const epoch=++revision;
    const data={excerpt:excerpt.value.trim(),question:question.value.trim(),mode:mode.value,consent:true};
    const fingerprint=JSON.stringify(data);if(requestFingerprint!==fingerprint){requestFingerprint=fingerprint;requestId=crypto.randomUUID();}
    consent.checked=false;submit.disabled=true;result.replaceChildren();status.textContent='Checking access and generating a draft…';
    try{
      await window.cwCheckStudyAccessR155();if(epoch!==revision)return;
      const prepared=reuse?.prepare(root.dataset.marker,data);
      const response=await fetch(root.dataset.endpoint,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,headers:{'Content-Type':'application/json','X-CSRFToken':form.querySelector('[name=csrfmiddlewaretoken]').value,'X-CW-Account-Marker':root.dataset.marker,'Idempotency-Key':requestId},body:JSON.stringify(prepared?.data??data)});
      if(!response.ok){let detail='Generation unavailable. Use local study tools or retry later.';try{const failure=await response.json();if(typeof failure.detail==='string')detail=failure.detail;if(response.status===409){if(failure.code==='study_reuse_expired')reuse?.clear();if(failure.code!=='study_reuse_expired'){requestId=null;requestFingerprint=null;detail+=' A deliberate new submission will count as a new request.';}}if(response.status===403)reuse?.clear();}catch(_){}throw Error(detail);}
      let draft=await response.json();
      await window.cwCheckStudyAccessR155();
      const access=await fetch(root.dataset.endpoint+'&status=1',{credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal});
      if(!access.ok||(await access.json()).eligible!==true)throw Error('Academic access changed.');
      if(epoch!==revision||document.visibilityState!=='visible'||!root.isConnected)return;
      if(prepared)draft=reuse.complete(prepared,draft);
      if(draft.generated!==true||draft.verified!==false||typeof draft.answer!=='string'||typeof draft.evidence!=='string'||typeof draft.practice_question!=='string')throw Error('Invalid source evidence.');
      if(data.excerpt){
      if(!draft.evidence||!data.excerpt.includes(draft.evidence))throw Error('Invalid source evidence.');
      const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(data.excerpt))),b=>b.toString(16).padStart(2,'0')).join('');
      if(epoch!==revision||!root.isConnected)return;
      if(hash!==draft.source_sha256)throw Error('Invalid source reference.');
      }else if(draft.source_kind!=='general_knowledge'||draft.evidence!==''||draft.source_sha256!==null)throw Error('Invalid general response.');
      for(const [label,value] of [['Unverified draft',draft.answer],['Source evidence',draft.evidence],['Practice question',draft.practice_question]]){if(!value)continue;const h=document.createElement('h2'),p=document.createElement('p');h.textContent=label;p.textContent=value;result.append(h,p);}
      requestId=null;requestFingerprint=null;status.textContent=data.excerpt?'Review against your original material.':'General knowledge draft: verify independently.';
    }catch(error){if(epoch===revision)status.textContent=error&&typeof error.message==='string'?error.message:'Generation unavailable. Use local study tools or retry later.';}
    finally{if(epoch===revision){pending=null;submit.disabled=false;}}
  });
})();
