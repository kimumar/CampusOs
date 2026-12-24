/* Public-only device cache. Browser chat still requires online authorization. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.CWReviewedKnowledgeR301=api;})(globalThis,function(){'use strict';
 const KEY='cw.reviewed.public.r301',MAX=128000,SET_MAX=768000,ENVELOPE_MAX=1600000,fields=['id','topic','discipline','summary','revision','published_at','attribution','source_url','provider','license','license_evidence_url','reviewed_at','expires_at','pack_sha256'];
 const norm=s=>s.normalize('NFC').trim().toLowerCase().replace(/\s+/gu,' ');
 function topic(q){if(typeof q!=='string'||q.length>300||/\b(?:my|mine|private|notes|documents|lecture notes)\b/i.test(q))return null;const m=/^(?:what is|what are|define|explain) ([\p{L}][\p{L}\p{M}\p{N} -]{0,119})\??$/iu.exec(q.trim());if(!m)return null;const p=norm(m[1]).split(' in ');return p.length<=2&&p.every(Boolean)?p:null;}
 // Only explicitly public, bounded topic comparisons and a one-turn discipline
 // follow-up. Never reuse private notes, a generated answer or an inferred topic.
 function query(q,previous){
  const evidence=evidenceQuery(q);if(evidence)return evidence;
  const direct=topic(q);if(direct)return {topic:direct[0],disciplines:direct.slice(1),comparison:false};
  if(typeof q!=='string'||q.length>300||/\b(?:my|mine|private|notes|documents)\b/i.test(q))return null;
  const term='[\\p{L}][\\p{L}\\p{M}\\p{N} -]{0,79}',cmp=new RegExp('^compare ('+term+') in ('+term+') (?:vs\\.?|versus) ('+term+')\\??$','iu').exec(q.trim());
  if(cmp){const t=norm(cmp[1]),a=norm(cmp[2]),b=norm(cmp[3]);if(a!==b&&!t.includes(' in ')&&!a.includes(' in ')&&!b.includes(' in '))return {topic:t,disciplines:[a,b],comparison:true};return null;}
  const follow=new RegExp('^(?:what about|and) in ('+term+')\\??$','iu').exec(q.trim());
  if(!follow||!previous||previous.generated!==false||previous.premium!==false||typeof previous.answer!=='string'||! /^(?:1\. )?Reviewed public study material \(not independent proof\):/.test(previous.answer))return null;
  const prior=topic(previous.question);if(!prior)return null;
  return {topic:prior[0],disciplines:[norm(follow[1])],comparison:false};
 }
 // Explicit public evidence requests use only local exact topic keys. No prompt is uploaded.
 function evidenceQuery(q){
  if(typeof q!=='string'||q.length>300||/\b(?:my|mine|private|notes|documents)\b/i.test(q))return null;
  const m=/^(?:reviewed evidence for|compare reviewed evidence for) (.+?)\??$/iu.exec(q.trim());if(!m)return null;
  const raw=m[1].split(/ (?:vs\.?|versus) /iu);if(raw.length>3||(/^compare /i.test(q.trim())&&raw.length<2))return null;
  const targets=raw.map(t=>topic('Define '+t));if(targets.some(t=>!t)||new Set(targets.map(t=>JSON.stringify(t))).size!==targets.length)return null;
  return {topic:targets[0][0],disciplines:targets[0].slice(1),comparison:false,evidence:targets};
 }
 async function digest(s,crypto){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),x=>x.toString(16).padStart(2,'0')).join('');}
 function unpack(p){
  if(!p||Object.keys(p).length!==2)throw Error('Invalid reviewed knowledge.');
  if(p.schema===1&&Array.isArray(p.records)&&p.records.length<=512)return p.records;
  if(p.schema!==2||!Array.isArray(p.partitions)||p.partitions.length<1||p.partitions.length>16)throw Error('Invalid reviewed knowledge.');
  const rows=[];for(const part of p.partitions){if(!part||Object.keys(part).length!==1||!Array.isArray(part.records)||part.records.length<1||part.records.length>512||new TextEncoder().encode(JSON.stringify(part)).length>MAX)throw Error('Invalid knowledge partition.');rows.push(...part.records);if(rows.length>2048)throw Error('Knowledge row limit.');}return rows;
 }
 async function validate(b,account,epoch,paid,now,crypto){if(!b||b.account!==account||b.epoch!==epoch||b.paid!==paid||!Number.isInteger(b.expires_at)||b.expires_at*1000<=now||b.expires_at*1000>now+900000||typeof b.payload!=='string'||new TextEncoder().encode(b.payload).length>SET_MAX||!(/^[a-f0-9]{64}$/).test(b.digest)||await digest(b.payload,crypto)!==b.digest)throw Error('Reviewed public knowledge unavailable.');const p=JSON.parse(b.payload);if(p.schema===1&&new TextEncoder().encode(b.payload).length>MAX)throw Error('Oversized legacy payload.');const rows=unpack(p);for(const r of rows){if(!r||Object.keys(r).length!==fields.length||fields.some(k=>typeof r[k]!=='string'||!r[k]||r[k].length>2000)||!Number.isFinite(Date.parse(r.reviewed_at))||!Number.isFinite(Date.parse(r.expires_at))||Date.parse(r.reviewed_at)>now||Date.parse(r.expires_at)<=now||Date.parse(r.expires_at)<b.expires_at*1000)throw Error('Expired or invalid knowledge.');}return rows;}
 function select(q,rows,previous){const t=query(q,previous);if(!t)return null;
  const source=r=>`${r.attribution} — ${r.source_url} | revision ${r.revision} | ${r.license} | reviewed ${r.reviewed_at}`;
  const exact=s=>s;
  const references=(group,evidence)=>[...new Set(group.map(r=>source(r)+(evidence?` | provider ${r.provider} | record version date ${r.published_at} | license evidence ${r.license_evidence_url}`:"")))].sort();
  function describe(group,evidence=false){if(!group.length)return null;
   if(new Set(group.map(r=>norm(r.discipline))).size>1)return 'Reviewed sources are ambiguous. Specify the discipline; no meaning was assumed.';
   const refs=references(group,evidence),shown=refs.slice(0,3),more=refs.length>shown.length?'\nAdditional source references omitted: '+(refs.length-shown.length)+'.':'';
   const citations='\n\n'+(shown.length===1?'Source: ':'Sources:\n')+shown.join('\n')+more;
   if(new Set(group.map(r=>exact(r.summary))).size>1)return 'Reviewed sources disagree or differ in wording. Further academic review is required; no conclusion was selected.'+citations;
   const base='Reviewed public study material (not independent proof):\n'+group[0].summary+citations;
   return base+(evidence?'\nEvidence status: reviewed for admission, not independently verified for correctness. Matching wording does not establish independent corroboration. Review date is not proof of current factual accuracy.':'');
  }
  const bounded=text=>text&&text.length>3900?"Reviewed material exceeds this answer’s safe display limit. Request one narrower topic; no partial source was shown.":text;
  const matching=(topic,discipline)=>rows.filter(r=>norm(r.topic)===topic&&(!discipline||norm(r.discipline)===discipline));
  if(t.evidence)return bounded('Reviewed evidence comparison (local selection):\n\n'+t.evidence.map(([topic,discipline])=>`${topic}${discipline?' in '+discipline:''}:\n${describe(matching(topic,discipline),true)??'No currently reviewed material for this topic and discipline.'}`).join('\n\n')+'\n\nSeparate source statements; no verified synthesis or conclusion of equivalence.');
  if(!t.comparison)return bounded(describe(matching(t.topic,t.disciplines[0])));
  const sections=t.disciplines.map(d=>`${d}:\n${describe(matching(t.topic,d))??'No currently reviewed material for this discipline.'}`);
  return bounded(`Cross-disciplinary reviewed material for ${t.topic}:\n\n${sections.join('\n\n')}\n\nThese are separate source perspectives, not a verified synthesis or proof of equivalence.`);
 }
 async function assemble(b,prior,fetchPart,fetchFull,guard,account,epoch,paid,now,crypto){
  const manifest=b.partition_manifest;
  if(!Array.isArray(manifest)||!manifest.length||manifest.length>16||b.account!==account||b.epoch!==epoch||b.paid!==paid||!Number.isInteger(b.expires_at)||b.expires_at*1000<=now()||b.expires_at*1000>now()+900000||!(/^[a-f0-9]{64}$/).test(b.digest)||typeof fetchPart!=='function')throw Error('Invalid knowledge manifest.');
  let bytes=0;for(let i=0;i<manifest.length;i++){const m=manifest[i];if(!m||m.index!==i||!(/^[a-f0-9]{64}$/).test(m.digest)||!Number.isInteger(m.bytes)||m.bytes<1||m.bytes>MAX)throw Error('Invalid knowledge partition descriptor.');bytes+=m.bytes;}
  if(bytes+manifest.length-1+new TextEncoder().encode('{"partitions":[],"schema":2}').length>SET_MAX)throw Error('Oversized knowledge manifest.');
  const cached=new Map();if(prior){try{const p=JSON.parse(prior.payload);if(p.schema===2)for(const part of p.partitions){const raw=JSON.stringify(part);cached.set(await digest(raw,crypto),raw);}}catch(_){}}
  // Bound round trips; a cold or substantially changed cache uses one full fetch.
  if(manifest.filter(m=>!cached.has(m.digest)).length>4){if(typeof fetchFull!=='function')throw Error('Full knowledge refresh required.');guard();const full=await fetchFull();guard();if(!full||full.account!==account||full.epoch!==epoch||full.paid!==paid||full.digest!==b.digest||full.partition_manifest!==undefined)throw Error('Knowledge set changed.');return full;}
  let expiry=b.expires_at;const parts=[];for(const m of manifest){guard();let raw=cached.get(m.digest);if(raw===undefined){const r=await fetchPart(m.index,b.digest);guard();if(!r||r.account!==account||r.epoch!==epoch||r.paid!==paid||r.digest!==b.digest||r.index!==m.index||r.part_digest!==m.digest||!Number.isInteger(r.expires_at)||r.expires_at*1000<=now()||r.expires_at*1000>now()+900000)throw Error('Knowledge partition access changed.');expiry=Math.min(expiry,r.expires_at);raw=r.fragment;}
   if(typeof raw!=='string'||new TextEncoder().encode(raw).length!==m.bytes||await digest(raw,crypto)!==m.digest)throw Error('Invalid knowledge partition bytes.');parts.push(raw);}
  guard();const payload='{"partitions":['+parts.join(',')+'],"schema":2}';if(await digest(payload,crypto)!==b.digest||expiry*1000<=now())throw Error('Incomplete or expired knowledge set.');
  const {partition_manifest:ignored,...rest}=b;return {...rest,payload,expires_at:expiry};
 }
 async function refresh({fetchBundle,fetchPart,fetchFull,storage,account,epoch,paid,guard,crypto,now=()=>Date.now()}){guard();let prior=null;try{const raw=storage.getItem?.(KEY);if(typeof raw==='string'&&new TextEncoder().encode(raw).length<=ENVELOPE_MAX){const x=JSON.parse(raw);if(x.account===account&&x.epoch===epoch&&x.paid===paid&&typeof x.payload==='string'&&new TextEncoder().encode(x.payload).length<=SET_MAX&&(/^[a-f0-9]{64}$/).test(x.digest)&&await digest(x.payload,crypto)===x.digest)prior=x;}}catch(_){}guard();let b=await fetchBundle(prior?.digest??null);guard();if(b.partition_manifest!==undefined){b=await assemble(b,prior,fetchPart,fetchFull,guard,account,epoch,paid,now,crypto);}else if(b.payload===null){if(!prior||b.digest!==prior.digest)throw Error('Invalid cache revalidation.');b={...b,payload:prior.payload};}const rows=await validate(b,account,epoch,paid,now(),crypto);guard();if(b.expires_at*1000<=now())throw Error('Knowledge lease expired during validation.');try{const raw=JSON.stringify(b);if(rows.length&&new TextEncoder().encode(raw).length<=ENVELOPE_MAX)storage.setItem(KEY,raw);else storage.removeItem(KEY);}catch(_){}return {bundle:b,rows};}
 return {KEY,MAX,topic,query,validate,select,refresh};
});
