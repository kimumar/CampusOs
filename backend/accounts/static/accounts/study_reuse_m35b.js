/* One ephemeral, device-held academic response. No localStorage, transcript upload,
   cross-account cache, inferred source permission or background retry. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.CWStudyReuseM35B=api;})(typeof window!=='undefined'?window:globalThis,function(){
  'use strict';
  const clone=x=>JSON.parse(JSON.stringify(x));
  const eligible=d=>d&&d.consent===true&&(d.excerpt===undefined||d.excerpt==='')&&d.progression===undefined&&['ask','generate',undefined].includes(d.action)&&!['visual','assess'].includes(d.mode);
  const sourceEligible=(scope,d)=>typeof scope==='string'&&scope.includes('m50c-source-witness')&&d?.action==='generate'&&d.consent===true&&d.mode==='explain'&&typeof d.excerpt==='string'&&d.excerpt.length>=40&&d.excerpt.length<=2400;
  const sourceResult=(scope,d,r)=>sourceEligible(scope,d)&&r?.generated===true&&r.verified===false&&r.generation_tier==='plus'&&r.answer===r.evidence&&typeof r.evidence==='string'&&r.evidence.length>=12&&r.evidence.length<=500&&Number.isSafeInteger(r.evidence_start)&&r.evidence_start>=0&&Array.from(d.excerpt).slice(r.evidence_start,r.evidence_start+Array.from(r.evidence).length).join('')===r.evidence&&r.practice_question===''&&/^[0-9a-f]{64}$/.test(r.source_sha256)&&Number.isInteger(r.evidence_start)&&r.evidence_start>=0&&!r.context_clarification&&!r.drawing&&!r.practice_items;
  function validToken(token,now){if(typeof token!=='string'||token.length>260)return false;const p=token.split('.');return p.length===6&&p[0]==='m50c3'&&/^\d{1,12}$/.test(p[1])&&Number(p[1])*1000>now&&Number(p[1])*1000<=now+300000&&/^[0-9a-f]{64}$/.test(p[4])&&/^[0-9a-f]{64}$/.test(p[5]);}
  function create(clock=()=>Date.now()){
    let entry=null,numberEntry=null,academicEntry=null,revision=0,academicRevision=0;
    function clear(){entry=null;numberEntry=null;academicEntry=null;revision++;}
    function clearAcademic(){academicEntry=null;academicRevision++;if(entry&&sourceEligible(entry.scope,entry.data))entry=null;}
    function numeric(scope,step,prior,compute){
      if(!scope||step?.kind!=='numeric'||step.operator!==undefined||step.condition!==null)return compute();
      const key=JSON.stringify([scope,step.question,prior]);if(key.length>600)return compute();const now=clock();
      if(numberEntry?.key===key&&now>=numberEntry.at&&now-numberEntry.at<300000)return clone(numberEntry.value);
      numberEntry=null;const value=compute();if(value&&Number.isFinite(value.value)&&typeof value.text==='string'&&value.text.length<=1200)numberEntry={key,at:now,value:clone(value)};return value;
    }
    function academic(scope,rows,compute){
      if(!scope||!Array.isArray(rows)||!rows.length||rows.length>5||rows.some(r=>!r||!r.passage_sha256||!r.prepared_sha256||!Number.isInteger(r.revision))){academicEntry=null;return compute();}
      const key=JSON.stringify([scope,rows]);if(key.length>12000){academicEntry=null;return compute();}const now=clock();
      if(academicEntry?.key===key&&now>=academicEntry.at&&now-academicEntry.at<300000)return academicEntry.value;
      academicEntry=null;const value=compute();if(typeof value==='string'&&value.length<=12000)academicEntry={key,at:now,value};return value;
    }
    function prepare(scope,data){
      const q=data?.question,normalized=typeof q==='string'&&/^[A-Za-z][A-Za-z0-9 ?.,\-]{0,299}$/.test(q.trim())?{...data,question:q.trim().split(/\s+/).join(' ')}:data;
      const key=JSON.stringify([scope,normalized]),current=entry;
      if(current&&(!validToken(current.result.reuse_receipt,clock())||current.scope!==scope))clear();
      const hit=(eligible(data)||sourceEligible(scope,data))&&entry&&entry.key===key?entry:null;
      return {scope,key,revision,academicRevision,original:data,data:hit?{...data,reuse_receipt:hit.result.reuse_receipt}:data,hit};
    }
    function complete(prepared,result){
      if(prepared.revision!==revision||sourceEligible(prepared.scope,prepared.original)&&prepared.academicRevision!==academicRevision)throw Error('Saved response access changed.');
      if(result?.reuse_approved===true){
        if(!prepared.hit||entry!==prepared.hit||!validToken(prepared.hit.result.reuse_receipt,clock())||!validToken(result.reuse_receipt,clock())||result.reuse_receipt.split('.')[4]!==prepared.hit.result.reuse_receipt.split('.')[4]||(result.generation_tier!==undefined&&result.generation_tier!==prepared.hit.result.generation_tier))throw Error('Saved study response is no longer current.');
        result={...clone(prepared.hit.result),reuse_receipt:result.reuse_receipt,...(result.usage===undefined?{}:{usage:result.usage})};
      }
      if(sourceResult(prepared.scope,prepared.original,result)&&validToken(result.reuse_receipt,clock())&&JSON.stringify(result).length<=20000){entry={scope:prepared.scope,key:prepared.key,result:clone(result),data:clone(prepared.original)};}else if(eligible(prepared.data)&&result?.generated===true&&result.verified===false&&result.source_kind==='general_knowledge'&&result.source_sha256===null&&result.evidence===''&&Array.isArray(result.practice_items)&&result.practice_items.length>0&&result.practice_items.every(x=>x.kind==='calculation')&&typeof result.answer==='string'&&result.answer.length<=3600&&validToken(result.reuse_receipt,clock())&&JSON.stringify(result).length<=20000){entry={scope:prepared.scope,key:prepared.key,result:clone(result)};}else if(prepared.hit)clear();
      return result;
    }
    return {prepare,complete,clear,clearAcademic,numeric,academic};
  }
  return {create};
});
