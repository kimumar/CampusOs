/* Deterministic local plan state. No new worker, raw record upload or generated answers. */
((root)=>{'use strict';
const base=typeof module!=='undefined'&&module.exports?require('./planning_r155.js'):root.CWPlanningR155;
const modes=['mission','autopilot','tomorrow','catch_up','quick','rescue','assistant'];
const dateKey=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const wall=value=>{const d=new Date(value);if(!Number.isFinite(+d))throw Error('Invalid date');const x=new Date(+d+3600000);return new Date(x.getUTCFullYear(),x.getUTCMonth(),x.getUTCDate(),x.getUTCHours(),x.getUTCMinutes(),x.getUTCSeconds());};
const nextDay=(d,n)=>new Date(d.getFullYear(),d.getMonth(),d.getDate()+n);
const validMode=(mode,info)=>modes.includes(mode)&&info.modes.includes(mode);
const id=(date,task)=>`${date}:${task}`;
const empty=account=>({account,revision:0,plans:[],completed:[],auto:false});
function goalRequirement(goal,courses){
 if(!goal)return null;const {scale,previous,previousUnits,target}=goal;
 if(![4,5].includes(scale)||![previous,target].every(v=>Number.isFinite(v)&&v>=0&&v<=scale)||!Number.isInteger(previousUnits)||previousUnits<0||previousUnits>10000||previousUnits===0&&previous!==0||!courses.length||courses.some(c=>!Number.isInteger(c.payload.units)||c.payload.units<0||c.payload.units>100))throw Error('Review CGPA scale, prior results and complete current credit load.');
 const current=courses.reduce((s,c)=>s+c.payload.units,0);if(current<=0||current>10000)throw Error('Credit load exceeds planning range');
 const required=(target*(previousUnits+current)-previous*previousUnits)/current,maximum=(previous*previousUnits+scale*current)/(previousUnits+current);
 return {required_average:Math.max(0,required),maximum_cgpa:maximum,feasible:required<=scale+1e-9,current_units:current};
}
// Reuse the authenticated revision vault projection and M40C comparisons. Do not persist raw evidence.
function revisionPriorities(info,auth,v,now,rv){
 if(!auth||auth.account!==info.account||auth.epoch!==info.epoch||!Array.isArray(auth.course_ids)||!(auth.history_days===null||Number.isInteger(auth.history_days)&&auth.history_days>=0))throw Error('Revision scope changed.');
 const active=new Set((info.course||[]).filter(c=>!c.deleted&&!c.review_required&&c.payload?.archived!==true&&auth.course_ids.includes(c.id)).map(c=>c.id)),days=auth.history_days===null?14:Math.min(14,auth.history_days);if(!days)return [];
 const data=rv.adaptiveView(rv.normalize(v,info.account,now)),mastery=rv.projection(data,now,days,active).mastery,matched=rv.recoveryComparisons(data,info.account,now,days,active),groups=new Map();
 for(const t of mastery){if(!t.needs_review||!active.has(t.course_id)||typeof t.topic!=='string'||!t.topic.trim())continue;const g=groups.get(t.course_id)||{id:t.course_id,topics:[],decline:false};if(g.topics.length<2&&!g.topics.includes(t.topic.slice(0,120)))g.topics.push(t.topic.slice(0,120));groups.set(g.id,g);}
 for(const [id,r] of matched){if(!active.has(id)||r.pairs<3||r.earlier_correct-r.recent_correct<2)continue;const g=groups.get(id)||{id,topics:[],decline:false};g.decline=true;groups.set(id,g);}
 for(const s of rv.prerequisiteEvidence(data,now,days,active).signals){const g=groups.get(s.course_id)||{id:s.course_id,topics:[],decline:false};if(g.topics.length<2&&!g.topics.includes(s.topic.slice(0,120)))g.topics.push(s.topic.slice(0,120));groups.set(g.id,g);}
 // Match routines over the authorized observation window (bounded to 90 days in matchedTrials).
 // A recommendation alone does not increase course urgency or override the timetable.
 const trials=rv.matchedTrials(data,now,auth.history_days,active);for(const id of active){const ranked=rv.scoredRoutine(trials.filter(t=>t.course_id===id));if(!ranked)continue;const g=groups.get(id)||{id,topics:[],decline:false};g.routine={kind:ranked.routine,trials:ranked.trials};groups.set(id,g);}return [...groups.values()].sort((a,b)=>a.id.localeCompare(b.id));
}
const routineLabels={duration:'Timed study',retrieval:'Active recall',practice:'Scored question practice'};
function tasks(info,now,weak=[]){const courses=(info.course||[]).filter(r=>!r.deleted&&!r.review_required&&r.payload?.archived!==true);const by=new Map(courses.map(r=>[r.id,r]));if(by.size!==courses.length)throw Error('Conflicting current courses');
 const credits=id=>{const n=by.get(id)?.payload.units;return Number.isInteger(n)&&n>0&&n<=100?n:0;};
 const evidence=new Map(weak.filter(r=>by.has(r.id)).map(r=>[r.id,r])),difficulty=new Map([...evidence].filter(([,r])=>r.decline||r.topics.length));
 return [...info.task.filter(r=>!r.deleted&&!r.review_required&&r.payload.archived!==true&&(!r.payload.course_id||by.has(r.payload.course_id))&&(!['exam','test'].includes(r.payload.kind)||wall(r.payload.due_at)>now)).map(r=>({id:r.id,title:r.payload.title,course_id:r.payload.course_id??'',course_units:credits(r.payload.course_id),task_kind:r.payload.kind,deadline_at:wall(r.payload.due_at).toISOString(),done:r.payload.done===true,priority:wall(r.payload.due_at)<=now?100:wall(r.payload.due_at)-now<=3*86400000?90:wall(r.payload.due_at)-now<=7*86400000?55:10,preferred_minutes:30})),...courses.map(r=>({id:'course:'+r.id,title:(difficulty.has(r.id)?'Review recorded difficulty: ':'Review ')+r.payload.code+' · '+r.payload.title+(difficulty.get(r.id)?.topics.length?' · '+difficulty.get(r.id).topics.join(', '):'')+(evidence.get(r.id)?.routine?' · Try '+routineLabels[evidence.get(r.id).routine.kind]:''),...(evidence.get(r.id)?.routine?{study_routine:{...evidence.get(r.id).routine}}:{}),course_id:r.id,course_units:credits(r.id),task_kind:'review',deadline_at:'',done:false,priority:difficulty.has(r.id)?76:10,preferred_minutes:30}))];
}
// Current course selection is derived exclusively from authenticated metadata.
function currentCourse(info,code){const compact=s=>typeof s==='string'?s.replace(/\s+/g,'').toUpperCase():'';if(!/^[A-Z]{2,8}\d{3,4}[A-Z]?$/.test(compact(code)))return null;const matches=(info.course||[]).filter(r=>r&&typeof r.id==='string'&&r.id&&!r.deleted&&!r.review_required&&r.payload?.archived!==true&&compact(r.payload?.code)===compact(code));return matches.length===1?matches[0]:null;}
function draft(info,state,mode,options,actualNow=new Date(),weak=[]){
 if(!validMode(mode,info)||state.account!==info.account)throw Error('Planning access changed');
 const now=wall(actualNow), day=nextDay(now,mode==='tomorrow'?1:0), today=dateKey(now);
 const {budget,start,end,commitments=[],examId='',topics=[]}=options;
 if(!Number.isInteger(budget)||budget<15||budget>240||!Number.isInteger(start)||!Number.isInteger(end)||start<0||end>1440||end-start<15||!Array.isArray(commitments)||commitments.some(c=>!Array.isArray(c)||c.length!==2||!c.every(Number.isInteger)||c[0]<0||c[1]>1440||c[0]>=c[1]))throw Error('Choose a valid study window and budget');
 const goal=options.goal??null;if(goal&&info.cgpa_allowed!==true)throw Error('CGPA goal access unavailable');
 const goalResult=goalRequirement(goal,(info.course||[]).filter(r=>!r.deleted&&!r.review_required&&r.payload?.archived!==true));
 if(!Array.isArray(weak)||weak.length>100||weak.some(x=>!x||typeof x.id!=='string'||typeof x.decline!=='boolean'||!Array.isArray(x.topics)||x.topics.length>2||x.topics.some(t=>typeof t!=='string'||!t.trim()||t.length>120)||x.routine!==undefined&&(!x.routine||!Object.hasOwn(routineLabels,x.routine.kind)||!Number.isInteger(x.routine.trials)||x.routine.trials<2||x.routine.trials>20))||new Set(weak.map(x=>x.id)).size!==weak.length)throw Error('Invalid revision evidence scope');
 const courseId=options.courseId??'';
 if(typeof courseId!=='string'||courseId&&((info.course||[]).filter(r=>r.id===courseId&&!r.deleted&&!r.review_required&&r.payload?.archived!==true).length!==1))throw Error('Selected course is unavailable; review current courses.');
 const candidates=tasks(info,now,weak).filter(t=>!t.done&&(!courseId||t.course_id===courseId));const strategy=options.strategy??'current';if(!['current','credit','revision','deadline'].includes(strategy)||strategy!=='current'&&mode!=='assistant')throw Error('Invalid study comparison strategy');if(strategy!=='current'){const weakIds=new Set(weak.filter(x=>x.decline||x.topics.length).map(x=>x.id));for(const r of candidates){const urgent=r.priority>=90;if(!urgent)r.priority=strategy==='credit'?Math.min(85,r.course_units*2+10):strategy==='revision'?(weakIds.has(r.course_id)?85:10):r.deadline_at?85:10;}}
 let remaining=candidates.filter(t=>mode!=='rescue'||['exam','test'].includes(t.task_kind));
 if(mode==='rescue'&&topics.length){const exam=remaining.find(t=>t.id===examId);if(!exam||!Array.isArray(topics)||topics.length>100||topics.some(t=>typeof t.title!=='string'||!t.title.trim()||t.title.length>160||!Number.isInteger(t.minutes)||t.minutes<15||t.minutes>240))throw Error('Select an upcoming exam and valid topics (15–240 minutes each)');remaining=(info.paid?topics:topics.slice(0,3)).flatMap((t,i)=>{const blocks=[];let left=t.minutes,j=0;while(left>=15){let size=Math.min(45,left);if(left-size>0&&left-size<15)size-=15-(left-size);if(size<15)break;blocks.push({...exam,id:`${exam.id}:topic:${i}:${t.title}:${t.minutes}:${j++}`,task_id:exam.id,title:t.title+' · '+exam.title,preferred_minutes:size,deadline_at:nextDay(new Date(exam.deadline_at),0).toISOString()});left-=size;}return blocks;});}
 const completedIds=new Set(state.plans.flatMap(p=>p.blocks.filter(b=>state.completed.includes(id(p.date,b.id))).map(b=>b.id)));
 if(mode==='rescue')remaining=remaining.filter(t=>!completedIds.has(t.id));
 if(mode==='catch_up'){
   const missed=state.plans.flatMap(p=>p.blocks.filter(b=>!state.completed.includes(id(p.date,b.id))&&(p.date<today||p.date===today&&b.end_minute<=now.getHours()*60+now.getMinutes())));
   const current=new Map(candidates.map(t=>[t.id,t]));const seen=new Set();remaining=[...missed.flatMap(b=>{const t=current.get(b.task_id||b.id);if(!t||completedIds.has(b.id)||seen.has(b.id))return [];seen.add(b.id);return [{...t,id:b.id,task_id:b.task_id,title:b.task_id?b.title:t.title,preferred_minutes:b.planned_minutes,deadline_at:b.task_id?nextDay(new Date(t.deadline_at),0).toISOString():t.deadline_at}];}),...candidates.filter(t=>!seen.has(t.id)&&t.task_kind==='assignment'&&new Date(t.deadline_at)<now)];
 }
 const lectures=info.lecture.map(r=>r.payload), cap=mode==='mission'||!info.paid?3:100;
 if(mode==='quick')remaining=base.select(remaining,1);else remaining=base.select(remaining,mode==='rescue'&&topics.length?800:cap);
 const plans=[];
 // Exam rescue schedules an initial set of topics before each recorded test/exam;
 // the student can generate further work after completing the current blocks.
 const count=mode==='rescue'?366:1; const reserved=new Set();
 for(let n=0;n<count;n++){
   const d=nextDay(day,n), key=dateKey(d);
   if(courseId&&state.plans.some(p=>p.date===key&&p.witness!==info.witness&&p.blocks.some(b=>b.course_id!==courseId)))throw Error('Other course blocks use older records. Review an all-course plan first.');
   const already=state.plans.filter(p=>p.date===key).flatMap(p=>p.blocks.filter(b=>state.completed.includes(id(key,b.id))||(courseId&&b.course_id!==courseId)||(mode==='catch_up'&&key===today&&b.start_minute>now.getHours()*60+now.getMinutes()&&!remaining.some(t=>t.id===b.id))).map(b=>[b.start_minute,b.end_minute]));
   const eligible=remaining.filter(t=>!reserved.has(t.id)&&!state.completed.includes(id(key,t.id)));
   const spent=already.reduce((sum,[s,e])=>sum+e-s,0), daily=mode==='rescue'?Math.floor(Math.min(180,budget)*.85):budget, limit=Math.min(mode==='quick'?30:daily,daily-spent);
   if(limit<15)continue;
   const plan=base.schedule(eligible,lectures,d,now,limit,{availableStart:start,availableEnd:end,commitments:[...commitments,...already]});
   if(mode==='rescue'&&topics.length){plan.blocks=plan.blocks.filter(b=>b.planned_minutes===b.preferred_minutes);plan.scheduled_minutes=plan.blocks.reduce((sum,b)=>sum+b.planned_minutes,0);plan.unused_minutes=limit-plan.scheduled_minutes;}
   for(const b of plan.blocks)reserved.add(b.id);
   if(courseId&&plan.blocks.length+already.length>100)throw Error('Too many saved blocks; review an all-course plan first.');
   if(plan.blocks.length)plans.push({...plan,witness:info.witness});
   if(reserved.size===remaining.length)break;
 }
 return {account:info.account,witness:info.witness,revision:state.revision,mode,options,goalResult,weak:weak.map(x=>({id:x.id,topics:[...x.topics],decline:x.decline,...(x.routine?{routine:{...x.routine}}:{})})).sort((a,b)=>a.id.localeCompare(b.id)),plans,unscheduled:remaining.filter(t=>!reserved.has(t.id)&&(mode==='rescue'||mode==='catch_up'||!state.completed.includes(id(dateKey(day),t.id)))).map(t=>t.title),created:+actualNow};
}
function confirm(info,state,proposal,explicit,actualNow=new Date(),weak=[]){
 if(explicit!==true||!proposal||proposal.account!==info.account||proposal.witness!==info.witness||proposal.revision!==state.revision||+actualNow<proposal.created||+actualNow-proposal.created>=300000)throw Error('Review a fresh plan before confirming');
 const recomputed=draft(info,state,proposal.mode,proposal.options,actualNow,weak);
 if(JSON.stringify(recomputed.weak)!==JSON.stringify(proposal.weak)||JSON.stringify(recomputed.goalResult)!==JSON.stringify(proposal.goalResult))throw Error('Evidence or goal changed. Review a new plan.');
 // A minute boundary, changed deadline or capacity invalidates a stale preview.
 if(JSON.stringify(recomputed.plans)!==JSON.stringify(proposal.plans))throw Error('Schedule changed. Review a new plan.');
 if(!proposal.plans.length)throw Error('No feasible study blocks');
 const dates=new Set(proposal.plans.map(p=>p.date));
 const moved=new Set(proposal.plans.flatMap(p=>p.blocks.map(b=>b.id))),courseId=proposal.options.courseId??'';
 const keep=state.plans.filter(p=>!dates.has(p.date)).map(p=>({...p,blocks:p.blocks.filter(b=>!['catch_up','rescue'].includes(proposal.mode)||!moved.has(b.id)||state.completed.includes(id(p.date,b.id)))})).filter(p=>p.blocks.length);
 for(const p of proposal.plans){const done=state.plans.filter(old=>old.date===p.date).flatMap(old=>old.blocks.filter(b=>state.completed.includes(id(p.date,b.id))||(courseId&&b.course_id!==courseId)||(proposal.mode==='catch_up'&&old.date===dateKey(wall(actualNow))&&old.witness===info.witness&&b.start_minute>wall(actualNow).getHours()*60+wall(actualNow).getMinutes()&&!moved.has(b.id))));const blocks=[...done,...p.blocks].sort((a,b)=>a.start_minute-b.start_minute);keep.push({...p,blocks,...(courseId?{scheduled_minutes:blocks.reduce((n,b)=>n+b.end_minute-b.start_minute,0)}:{})});}
 return {...state,revision:state.revision+1,plans:keep.sort((a,b)=>a.date.localeCompare(b.date)).slice(-366)};
}
function complete(state,date,task,actualNow=new Date()){
 const key=id(date,task);if(date!==dateKey(wall(actualNow))||state.completed.includes(key)||!state.plans.some(p=>p.date===date&&p.blocks.some(b=>b.id===task)))throw Error('Study block is not current or was completed');
 return {...state,revision:state.revision+1,completed:[...state.completed,key].slice(-6000)};
}
function validate(state,account){if(!state||state.account!==account||!Number.isSafeInteger(state.revision)||state.revision<0||typeof state.auto!=='boolean'||!Array.isArray(state.plans)||state.plans.length>366||!Array.isArray(state.completed)||state.completed.length>6000||state.completed.some(k=>typeof k!=='string'))throw Error('Invalid local plan');for(const p of state.plans){if(!/^\d{4}-\d{2}-\d{2}$/.test(p.date)||!Array.isArray(p.blocks)||p.blocks.length>100||p.blocks.some(b=>typeof b.id!=='string'||typeof b.title!=='string'||!Number.isInteger(b.start_minute)||!Number.isInteger(b.end_minute)||b.start_minute<0||b.end_minute>1440||b.start_minute>=b.end_minute))throw Error('Invalid local plan');}return state;}
// Local report only: completion markers are student-reported, not timer or
// attendance evidence. Duplicates and orphan/future entries cannot inflate it.
function weeklyProgress(info,state,actualNow=new Date()){
 if(info.report_allowed!==true||info.account!==state.account)throw Error('Academic report unavailable');
 validate(state,info.account);const today=wall(actualNow),end=dateKey(today),start=dateKey(nextDay(today,-6));
 const marked=new Set(state.completed),done=new Set(),days=new Set(),week=new Set(),scheduled=new Set();
 for(const p of state.plans){
   const parsed=new Date(p.date+'T12:00:00');if(!Number.isFinite(+parsed)||dateKey(parsed)!==p.date||p.date>end)continue;
   for(const b of p.blocks){const key=id(p.date,b.id);if(p.date>=start)scheduled.add(key);if(!marked.has(key)||done.has(key))continue;done.add(key);days.add(p.date);if(p.date>=start)week.add(key);}
 }
 let streak=0;const first=days.has(end)?0:1;
 for(let n=first;n<366&&days.has(dateKey(nextDay(today,-n)));n++)streak++;
 const weekDays=[...days].filter(d=>d>=start&&d<=end).length;
 return {start,end,planned_blocks:scheduled.size,completed_blocks:week.size,active_days:weekDays,streak_days:streak,scope:'local_planner_self_reported'};
}
// Shared read-only encrypted planner access. Existing envelope and AAD stay unchanged.
const vaultName=account=>'cw.planner.r156.'+account;
const vaultBytes=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0));
async function deriveVault(password,salt,crypto){if(typeof password!=='string'||password.length<12||password.length>256||salt.length!==16)throw Error('Invalid planner credentials');return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},await crypto.subtle.importKey('raw',new TextEncoder().encode(password),'PBKDF2',false,['deriveKey']),{name:'AES-GCM',length:256},false,['encrypt','decrypt']);}
function vaultEnvelope(raw,account){if(typeof raw!=='string'||raw.length>1024*1024)throw Error('Invalid planner backup');const e=JSON.parse(raw);if(e.version!==1||e.account!==account||typeof e.salt!=='string'||typeof e.iv!=='string'||typeof e.cipher!=='string')throw Error('Invalid or foreign planner backup');if(vaultBytes(e.salt).length!==16||vaultBytes(e.iv).length!==12)throw Error('Invalid planner backup parameters');return e;}
async function readVault(raw,key,account,crypto){const e=vaultEnvelope(raw,account);return validate(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:vaultBytes(e.iv),additionalData:new TextEncoder().encode(vaultName(account))},key,vaultBytes(e.cipher)))),account);}
async function openVault(raw,password,account,crypto){const e=vaultEnvelope(raw,account);const key=await deriveVault(password,vaultBytes(e.salt),crypto);return readVault(raw,key,account,crypto);}
function todayProgress(info,state,actualNow=new Date()){
 if(info.account!==state.account||!info.modes.includes('mission'))throw Error('Daily mission unavailable');validate(state,info.account);
 const today=dateKey(wall(actualNow)),done=new Set(state.completed),blocks=new Map();let stale=false;
 for(const p of state.plans)if(p.date===today){if(p.witness!==info.witness)stale=true;for(const b of p.blocks){const k=id(today,b.id);if(blocks.has(k))throw Error('Conflicting current plan');blocks.set(k,b);}}
 return {date:today,total:blocks.size,complete:[...blocks.keys()].filter(k=>done.has(k)).length,stale,streak:info.report_allowed===true?weeklyProgress(info,state,actualNow).streak_days:null,scope:'local_planner_self_reported'};
}
function reviewCoverage(preview,budget){if(!Number.isInteger(budget)||budget<15||budget>240||!Array.isArray(preview?.plans)||!Array.isArray(preview.unscheduled))throw Error('Invalid planning preview');const rows=preview.plans.flatMap(p=>p.blocks),scheduled=rows.reduce((n,b)=>n+b.planned_minutes,0);if(!Number.isInteger(scheduled)||scheduled<0||scheduled>budget)throw Error('Invalid planning coverage');const short=rows.filter(b=>Number.isInteger(b.preferred_minutes)&&b.planned_minutes<b.preferred_minutes).length;return `${scheduled}/${budget} requested minutes scheduled; ${budget-scheduled} not allocated. ${preview.unscheduled.length} selected items without a block; ${short} shortened blocks. Review omissions and deadlines before confirming. This is schedule coverage, not predicted grades.`;}
const api={currentCourse,draft,confirm,complete,empty,validate,wall,dateKey,weeklyProgress,goalRequirement,revisionPriorities,vaultName,deriveVault,readVault,openVault,todayProgress,reviewCoverage};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.CWPlanningR156=api;
})(globalThis);
