'use strict';
const a=require('node:assert/strict'),{webcrypto:c,createHash}=require('node:crypto'),r=require('../backend/accounts/static/accounts/revision_r146.js');
(async()=>{const owner='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',other='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',now=Date.parse('2026-12-14T00:00:00Z');
const digest=(kind,id)=>createHash('sha256').update(JSON.stringify([owner,kind,[id]])).digest('hex');
const note=digest('lesson_note','n1'),material=digest('material','m1'),recall=digest('recall_session','r1');
const left=r.empty(owner),right=r.empty(owner);left.revision_privacy={record_digests:[note]};right.revision_privacy={record_digests:[material,recall]};
const merged=r.merge(left,right,owner,now).next;a.deepEqual(new Set(merged.revision_privacy.record_digests),new Set([note,material,recall]));
const cleared=r.clearRevision(merged,'cccccccc-cccc-cccc-cccc-cccccccccccc',now);a.deepEqual(new Set(cleared.revision_privacy.record_digests),new Set([note,material,recall]));a.throws(()=>r.merge(cleared,merged,owner,now),/clear witness/);
const salt=c.getRandomValues(new Uint8Array(16)),password='synthetic r273 secure passphrase',key=await r.derive(password,salt,c);const sealed=await r.seal(cleared,key,salt,c);const opened=await r.open(sealed,password,owner,c,now);a.deepEqual(opened.data.revision_privacy,cleared.revision_privacy);await a.rejects(r.open(sealed,password,other,c,now));
for(const invalid of [['raw note text'],[note,note],Array(4097).fill(note)]){const bad=r.empty(owner);bad.revision_privacy={record_digests:invalid};a.throws(()=>r.normalize(bad,owner,now),/witness/);}
console.log('PASS R273: opaque native private record witnesses survive browser merge, clear and encrypted transfer; stale, malformed and foreign backups rejected.');})().catch(e=>{console.error(e);process.exitCode=1;});
