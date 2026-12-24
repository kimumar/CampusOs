const assert=require('node:assert/strict');
const v=require('../backend/accounts/static/accounts/chat_vault_r161.js');
const answer='Feedback: Revisit units.\nHint: Use SI units.\nWorked correction: F = ma.\nNext practice (reinforce): Find the force for a 2 kg mass.\nGeneral subject knowledge, not a verified syllabus or source.';
const turn={question:'Explain force',answer,intent:null,destination:null,premium:false,generated:true,minutes:null,created:100};
assert.deepEqual(v.followUp(turn),{difficulty:'reinforce',question:'Find the force for a 2 kg mass.'});
for(const t of [null, {...turn,generated:false},{...turn,premium:true},{...turn,answer:'Other draft'},{...turn,answer:answer.replace('reinforce','official')},{...turn,answer:answer.replace('Find the force for a 2 kg mass.','x'.repeat(271))},{...turn,answer:answer.replace('Hint: Use SI units.','')},{...turn,answer:answer.replace('Hint: Use SI units.','Hint: Use SI units.\nNext practice (extend): Another question.')}])assert.equal(v.followUp(t),null);
const account='11111111-1111-1111-1111-111111111111',id='22222222-2222-2222-2222-222222222222';
let state=v.newChat(v.empty(account),id,'Physics',1);state=v.append(state,id,turn,100);const old=JSON.stringify(state);assert.deepEqual(v.followUp(v.chat(state,id).turns[0]),{difficulty:'reinforce',question:'Find the force for a 2 kg mass.'});assert.equal(JSON.stringify(state),old);assert.throws(()=>v.validate(state,'33333333-3333-3333-3333-333333333333'));
console.log('Local follow-up draft validation, history unchanged, account isolation: passed.');
