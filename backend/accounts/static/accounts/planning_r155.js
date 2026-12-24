/* M23B initial local planner: port of AcademicMissionPlanner and AcademicAutopilotM02.
   Pure calculation only; no storage, scheduler, model or unconfirmed mutations. */
((root)=>{'use strict';
const text=v=>String(v??'').trim();
const dayKey=d=>`${d.getFullYear().toString().padStart(4,'0')}-${(d.getMonth()+1).toString().padStart(2,'0')}-${d.getDate().toString().padStart(2,'0')}`;
const valid=d=>d instanceof Date&&Number.isFinite(d.getTime());
const deadlineRank=v=>{const x=Date.parse(v);return Number.isFinite(x)?x:Infinity;};
const select=(candidates,max=3)=>{const used=new Set();return [...candidates].sort((a,b)=>(Number(b.priority)||0)-(Number(a.priority)||0)||(deadlineRank(a.deadline_at)-deadlineRank(b.deadline_at))||(Number(b.course_units)||0)-(Number(a.course_units)||0)||(text(a.id)<text(b.id)?-1:text(a.id)>text(b.id)?1:0)).filter(x=>{const id=text(x.id);if(!id||used.has(id)||x.done===true)return false;used.add(id);return true;}).slice(0,Math.max(0,max)).map(x=>({...x}));};
function schedule(priorities,lectures,day,now,budget,{availableStart=420,availableEnd=1320,commitments=[]}={}){
 if(!valid(day)||!valid(now)||!Number.isInteger(budget)||budget<15||budget>240||!Number.isInteger(availableStart)||!Number.isInteger(availableEnd)||availableStart<0||availableEnd>1440||availableEnd-availableStart<15||dayKey(day)<dayKey(now))throw Error('Choose a valid study day, window and 15–240 minutes.');
 const today=dayKey(day)===dayKey(now), weekday=day.getDay()||7, end=availableEnd;
 let cursor=today?Math.max(availableStart,now.getHours()*60+now.getMinutes()+1):availableStart;
 const occupied=[...commitments,...lectures.filter(l=>l.day===weekday).map(l=>[l.start_minute,l.end_minute])];if(occupied.some(c=>!Array.isArray(c)||c.length!==2||!c.every(Number.isInteger)||c[0]<0||c[1]>1440||c[0]>=c[1]))throw Error('Review invalid timetable or commitment times.');occupied.sort((a,b)=>a[0]-b[0]);
 const gaps=[];for(const [s,e] of occupied){if(e<=cursor)continue;if(s>cursor&&cursor<end)gaps.push([cursor,Math.min(end,s)]);cursor=Math.max(cursor,e);}if(cursor<end)gaps.push([cursor,end]);
 const blocks=[],unscheduled=[],selected=new Set();let remaining=budget;
 for(const p of priorities){const id=text(p.id);if(!id||selected.has(id)||p.done===true)continue;selected.add(id);const raw=text(p.deadline_at),deadline=raw?new Date(raw):null,has=valid(deadline),hard=has&&(deadline>now||['exam','test'].includes(p.task_kind));
 if(!has&&(raw||['exam','test'].includes(p.task_kind))){unscheduled.push({...p,unscheduled_reason:'Missing or invalid recorded deadline'});continue;}
 if(hard&&dayKey(deadline)<dayKey(day)){unscheduled.push({...p,unscheduled_reason:'Recorded deadline has passed for this planning date'});continue;}
 const limit=hard&&dayKey(deadline)===dayKey(day)?deadline.getHours()*60+deadline.getMinutes():end;
 const g=gaps.find(g=>Math.min(g[1],limit)-g[0]>=15);if(!g||remaining<15){unscheduled.push({...p,unscheduled_reason:remaining<15?'Study budget exhausted':hard?'No available block before recorded deadline':'No available study block'});continue;}
 const target=Number.isInteger(p.preferred_minutes)?Math.max(15,Math.min(45,p.preferred_minutes)):45,minutes=Math.min(target,remaining,Math.min(g[1],limit)-g[0]);
 blocks.push({...p,...(has&&!hard?{overdue_recovery:true}:{}),start_minute:g[0],end_minute:g[0]+minutes,planned_minutes:minutes});g[0]+=minutes;remaining-=minutes;
 }
 return {date:dayKey(day),blocks,unscheduled,scheduled_minutes:budget-remaining,unused_minutes:remaining};
}
const api={select,schedule};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.CWPlanningR155=api;
})(globalThis);
