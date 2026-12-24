"""Campus AI conversation turns. No server-side conversation or transcript table.
Only bounded current turns, approved typed tools, and explicit excerpt consent.
The initial daily message allowance uses one existing usage row per account/day.
M25B owns the final cross-feature generation quota configuration.
"""
import re
from .chat_router_r161 import route, ROUTES
from .assistant_contract_r136 import Authority, ContractDenied, TOOLS, deterministic


class ChatLimit(ValueError):pass


def owner(user):
    from accounts.academic_workspace_r141 import fresh_user
    from accounts.assessment_guard_r147 import require_protected_inactive
    current=fresh_user(user,'academic_coach')
    fresh_user(current,'study');require_protected_inactive(current)
    return current


def authority(user):
    from accounts.remote_enforcement_m11_r36 import pending_required
    from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
    from accounts.closure_rules_r40 import feature_allowed
    from cwic.access056 import decisions
    state=decisions(user)
    features={spec.feature for spec in TOOLS.values()}|{'cgpa','circles'}
    features.discard('guidance')
    enabled={f for f in features if feature_allowed(state,f,ACADEMIC_SWITCHES)}
    if pending_required(user,{'terms','privacy'}):enabled.clear()
    elif 'gigs' in enabled and pending_required(user,{'campus-gigs-disclaimer'}):enabled.remove('gigs')
    return Authority(str(user.pk),str(user.browser_security_epoch),frozenset({'guidance'}|enabled))



def delivery_authorizer(user, authorize):
    """Bind publication to the initial account epoch, feature set and tier."""
    from .access056 import decisions
    if not authorize():raise PermissionError('Academic access changed')
    u=owner(user);initial=authority(u);paid=bool(decisions(u)['paid_access'])
    witnesses=[]
    local_policy_revision=None
    def check():
        try:
            if not authorize():return False
            latest=owner(u)
            if local_policy_revision is not None:
                from .capacity_m27b import current
                if current()[0]!=local_policy_revision:return False
            return authority(latest)==initial and bool(decisions(latest)['paid_access'])==paid and all(w(latest) for w in witnesses)
        except PermissionError:return False
    def bind(witness):
        if not callable(witness) or len(witnesses)>=2:raise PermissionError('Invalid publication scope')
        witnesses.append(witness)
    def bind_local_policy(revision):
        nonlocal local_policy_revision
        if type(revision) is not int or revision<0 or local_policy_revision is not None:
            raise PermissionError('Invalid local policy publication scope')
        local_policy_revision=revision
    check.bind=bind
    check.bind_local_policy=bind_local_policy
    return check


def result_delivery_authorized(result, publish, generation_authorize):
    if not publish():return False
    if result.get('generated') is True or result.get('reuse_approved') is True:
        tier=result.get('generation_tier')
        if tier!='plus':return False
        return bool(generation_authorize('chat'))
    return True


def reserve(user, *, consume=True, request_id=None, payload=None):
    from .ai_quota_m25b import reserve_core,core_status,generation_status,CoreQuotaExceeded
    try:
        # Read every quota/status dependency before consuming the deterministic
        # core turn. A damaged generation counter must not charge a core message
        # and then fail the response while trying to render the combined status.
        generation=generation_status(user)
        if consume:
            from .ai_quota_rules_m25b import require_request_id
            request_id=require_request_id(request_id)
            result=reserve_core(user,request_id=request_id,payload=payload)
        else:
            result=core_status(user)
        result['generation']=generation
        return result
    except CoreQuotaExceeded as exc:
        raise ChatLimit(str(exc)) from exc


def status(user):
    from cwic.access056 import decisions
    u=owner(user)
    initial_paid=bool(decisions(u)['paid_access'])
    initial_authority=authority(u)
    usage=reserve(u,consume=False)
    from .capacity_m27b import current
    from .capacity_rules_m27b import chat_limits
    revision,capacity_policy=current()
    limits=chat_limits(capacity_policy)
    from .academic_assistant_views_r90 import readiness
    from .feature_gateway_r158 import generation_owner
    plus=initial_paid
    def ready_authority():
        return plus and generation_owner(u,'chat') is not None
    generation=usage['generation']
    has_budget=plus and generation['enabled'] is True and generation['daily_remaining']>0 and generation['monthly_remaining']>0 and usage['remaining']>0
    eligible,ready=readiness(ready_authority) if has_budget else (ready_authority(),False)
    current_user=owner(u)
    if bool(decisions(current_user)['paid_access'])!=plus or authority(current_user)!=initial_authority:raise PermissionError('Academic access changed')
    return {'generation_ready':ready and eligible,'generation_eligible':eligible,'chat_policy':limits,'account':str(u.pk),'epoch':str(u.browser_security_epoch),'paid':plus,'core_policy_revision':revision,'career':sorted(initial_authority.features & {'gigs','opportunities'}),'live_scope':sorted(initial_authority.features & {'connect','circles'}),'usage':usage}


def display(result, question=""):
    """Return a bounded text projection rather than internal records or tokens."""
    kind=result.get('kind');lines=[]
    variant=sum(map(ord,question.casefold()))%2
    # Compose only from the already authorized result; no new retrieval or inference.
    if isinstance(result.get('text'),str):lines.append(result['text'])
    if kind=='academic_records':
        rows=[]
        for r in result.get('records',[])[:20]:
            p=r.get('payload',{})
            if r.get('review_required'):continue
            if result['feature']=='courses': rows.append(f"{p.get('code','')} — {p.get('title','')} ({p.get('units','?')} units)")
            elif result['feature']=='timetable':
                def clock(v):return f'{v//60:02}:{v%60:02}' if type(v) is int and 0<=v<=1440 else '?'
                rows.append(f"{p.get('course_code') or p.get('manual_course_code') or p.get('title') or 'Lecture'} · day {p.get('day','?')} · {clock(p.get('start_minute'))}–{clock(p.get('end_minute'))}")
            else:rows.append(f"{p.get('title','Task')} · {p.get('due_at','')} · {'Completed' if p.get('done') else 'Pending'}")
        if rows:
            label={'courses':'course','timetable':'lecture','tasks':'task','planner':'task'}.get(result['feature'],'record')
            noun=label+('s' if len(rows)!=1 else '')
            lines.append((f'Here {"is" if len(rows)==1 else "are"} {len(rows)} {noun} from your synced records.' if variant else f'Your synced records show the following {len(rows)} {noun}.'))
            lines.extend(rows)
            if result['feature']=='timetable':lines.append('Check the current timetable before planning around these times.')
            elif result['feature'] in ('tasks','planner'):lines.append('Review the recorded dates and completion status before choosing your next task.')
        elif not lines:lines.append(result.get('notice') or 'No synced records available. Open the feature to review your local academic data.')
        if result.get('more'):lines.append('This is a limited view. Open the feature for more records.')
    elif kind=='career_results':
        for r in result.get('results',[])[:10]:
            entry=[' · '.join(str(r[k])[:180] for k in ('title','employer','compensation','deadline') if r.get(k))]
            for key in ('reasons','recommendation_reasons','match_checks'):
                if isinstance(r.get(key),list):entry.extend(str(reason)[:180] for reason in r[key][:3])
            for key in ('source','last_verified','nigeria_eligibility_status','funding_status','application_url','source_url'):
                if r.get(key):entry.append(f"{key.replace('_',' ').title()}: {str(r[key])[:1200]}")
            # Never cut a provenance link in half at the output limit.
            if len('\n'.join(lines+entry))+len(str(result.get('notice','')))>3450:
                lines.append('More verified results may be available in the manual catalogue.');break
            lines.extend(entry)
        if not lines:lines.append('No matching verified listings. Try a different search term.')
    elif kind=='practice_sample':
        for q in result.get('questions',[])[:3]:
            lines.append(str(q.get('question',''))[:400]);lines.extend(str(x)[:100] for x in q.get('options',[])[:8])
    elif kind=='local_plan_preview':
        minutes=result['parameters']['minutes']
        lines.append(f"Let's set aside {minutes} minutes for the proposed study plan. Review available time and current tasks in the planner. Nothing will be changed until you confirm it there." if variant else f"Review a {minutes}-minute proposed study plan in the planner. Check it against your timetable first. Nothing will be changed until you confirm it there.")
    elif kind=='local_forecast_preview':
        lines.append('Your recorded study activity can guide preparation, but cannot establish a future grade. Review the evidence on your device.')
    elif kind=='local_revision_preview':
        lines.append('Review your recorded revision activity on this device before deciding what to practise next.')
    elif kind=='competition_status':
        for row in result.get('competitions',[])[:10]:lines.append(f"{row.get('title','Competition')} · {row.get('state','')} · {'Joined' if row.get('joined') else 'Not joined'}")
    elif kind=='campus_life_results':
        rows=result.get('results',{})
        if isinstance(rows,dict):lines.append(rows.get('guidance','Open Campus Life for current notices.'))
        else:lines.append('Open Campus Life for current notices.')
    if isinstance(result.get('notice'),str):lines.append(result['notice'])
    return '\n'.join(lines)[:3600] or 'Open the relevant Campus Walk feature for the latest information.'


def composed_turn(u,steps,data,authorize,initial_paid,request_id):
    """Reuse the existing one-turn quota and typed read/preview contracts.
    No client-supplied tool list, writes, model calls or nested dispatch.
    """
    from .access056 import decisions
    from .academic_compute_r188 import evaluate_compiled,display as numeric_display,ComputeError
    from .assistant_contract_r136 import validate_tool
    auth=authority(u)
    # Defense in depth: only the explicitly supported bounded read/preview
    # subset can dispatch, even if a future router emits another typed tool.
    allowed_tools={'academic.courses.read','academic.timetable.read','academic.planner.read','study.plan.preview','study.plan.mode.preview'}
    if not isinstance(steps,list) or not 1<=len(steps)<=3:raise ContractDenied('Invalid combined task scope')
    for step in steps:
        if not isinstance(step,dict) or step.get('kind') not in {'read','preview','numeric','skipped'}:raise ContractDenied('Invalid combined task')
        if step['kind'] in {'read','preview'} and step.get('tool') not in allowed_tools:raise ContractDenied('Unsupported combined task')
        if step['kind'] in {'numeric','skipped'} and 'tool' in step:raise ContractDenied('Unexpected combined tool')
    def check():
        if not authorize() or authority(owner(u))!=auth or bool(decisions(owner(u))['paid_access'])!=initial_paid:
            raise PermissionError('Combined task access changed')
    def reply(text,usage):
        check()
        from .capacity_m27b import sampled_logical_metric
        sampled_logical_metric('paid_academic' if initial_paid else 'free_promo','backend_logical',request_id)
        return {'answer':text,'intent':None,'destination':None,'premium':False,'generated':False,'usage':usage,'minutes':None}
    check()
    usage=reserve(u,request_id=request_id,payload=data)
    check()
    # Check every required capability and all arithmetic before reading records.
    if any(step.get('tool') and TOOLS[step['tool']].feature not in auth.features for step in steps):
        return reply('At least one requested feature is unavailable under your current access policy. No combined records were retrieved.',usage)
    try:
        for step in steps:
            if step.get('tool'):validate_tool(step['tool'],step.get('args'),auth,auth)
    except ContractDenied:
        return reply('A requested task is invalid or unavailable. No combined records were retrieved.',usage)
    values={}
    try:
        for i,step in enumerate(steps):
            if step['kind']=='numeric':values[i]='Result: '+numeric_display(evaluate_compiled(step['expression'],strict=True))
    except ComputeError:
        return reply('A calculation is undefined or outside the supported range. Please correct it first; no combined records were retrieved.',usage)
    lines=[]
    for i,step in enumerate(steps):
        check()
        try:
            text=values[i] if i in values else step['text'] if step['kind']=='skipped' else display(deterministic(step['tool'],step['args'],auth,auth,user=u),step['question'])
        except ContractDenied:
            return reply('A requested record or feature is unavailable. No combined results were returned; nothing was changed.',usage)
        check()
        if len(text)>950:text=text[:950].rsplit('\n',1)[0]+'\n[Limited preview; open the feature for more.]'
        lines.append(str(i+1)+'. '+step['question']+'\n'+text)
    return reply('Here are the supported tasks in order. Nothing was changed.\n\n'+'\n\n'.join(lines),usage)


# A mixed device-first request may explicitly request up to two live read-only
# previews. Only stable enum values cross the network; local prompts and evidence
# never do. All sensitive listings remain ephemeral in the clients.
LIVE_READS = frozenset({'class group','class announcements','study circles','jobs','gigs','internships','opportunities','scholarships'})


def _local_live_preview(u,auth,target,paid,publication=None):
    from types import SimpleNamespace
    if target in {'jobs','gigs','internships','opportunities','scholarships'}:
        feature='gigs' if target in {'jobs','gigs','internships'} else 'opportunities'
        if not paid or feature not in auth.features:raise ContractDenied('Current Plus career access required')
        if feature=='gigs':name,args='career.gigs.read',{'query':target}
        elif target=='scholarships':name,args='career.opportunities.read',{'query':'scholarship'}
        else:name,args='career.opportunities.match',{}
        result=deterministic(name,args,auth,auth,user=u)
        if result.get('kind')!='career_results' or result.get('feature')!=feature:raise ContractDenied('Live catalogue unavailable')
        return display({**result,'results':result.get('results',[])[:3]})+'\nOpen the verified catalogue for current details and application requirements. Individual eligibility is not guaranteed.'
    if ('circles' if target=='study circles' else 'connect') not in auth.features:raise ContractDenied('Campus Life access required')
    from .academic_scope052 import preview_scope,preview_witness
    scope=preview_scope(u,target)
    if target=='class group':
        from .class_invite_r182 import current
        view=current(u)
        if current(u)!=view:raise ContractDenied('Class audience changed')
        witness=preview_witness(u,target,scope,view=view)
        if publication is not None:publication.bind(witness)
        group=view.get('group')
        if not group:return 'No current class audience was returned. Open Class group to review membership.'
        return 'Current class audience: '+' · '.join(str(group[k])[:160] for k in ('institution','department','level'))+'. Joining a group does not establish verified academic membership.'
    from .views import announcements_data,circles_data
    response=(announcements_data if target=='class announcements' else circles_data)(SimpleNamespace(user=u,method='GET',query_params={}))
    if response.status_code!=200:raise ContractDenied('Class or circle preview unavailable')
    rows=response.data.get('results',[])[:3]
    witness=preview_witness(u,target,scope,rows=rows)
    if publication is not None:publication.bind(witness)
    if not rows:return 'No current entries returned in the authorized view. Open Campus Life for the full current list.'
    # Titles only; no announcement instructions, private peer messages or invite
    # tokens are returned into the assistant's reasoning/history.
    return 'Current authorized preview (titles only):\n'+'\n'.join(str(r['title'])[:160] for r in rows)+'\nOpen Campus Life to review the original content; nothing has been accepted or changed.'


def local_turn(user,data,authorize,request_id,publication=None):
    """One shared authorization debit, with optional explicit live enum reads.
    No model invocation, local prompt, previous turns, or private evidence.
    """
    from .access056 import decisions
    from .capacity_m27b import current
    if not isinstance(data,dict) or set(data) not in ({'action'},{'action','live'},{'action','knowledge_digest'}) or data.get('action')!='local_turn':raise ValueError('Invalid local turn')
    live=data.get('live',[])
    if not isinstance(live,list) or len(live)>2 or any(type(x) is not str or x not in LIVE_READS for x in live) or len(set(live))!=len(live):raise ValueError('Invalid live preview scope')
    if not authorize():raise PermissionError('Account changed')
    u=owner(user);auth=authority(u);paid=bool(decisions(u)['paid_access']);revision=current()[0]
    def check():
        latest=owner(u)
        if not authorize() or authority(latest)!=auth or bool(decisions(latest)['paid_access'])!=paid or current()[0]!=revision:
            raise PermissionError('Local turn access changed')
    check()
    if publication is not None:publication.bind_local_policy(revision)
    knowledge=data.get('knowledge_digest')
    if 'knowledge_digest' in data:
        from .academic_distribution_r301 import snapshot
        if not isinstance(knowledge,str) or not re.fullmatch(r'[a-f0-9]{64}',knowledge):raise ValueError('Invalid public knowledge digest')
        def current_knowledge(_user=None):return snapshot()['digest']==knowledge
        if not current_knowledge():raise PermissionError('Public knowledge changed')
        if publication is not None:publication.bind(current_knowledge)
    usage=reserve(u,request_id=request_id,payload=data)
    check()
    if knowledge is not None and not current_knowledge():raise PermissionError('Public knowledge changed')
    previews=[]
    for target in live:
        try:
            text=_local_live_preview(u,auth,target,paid,publication) if publication is not None else _local_live_preview(u,auth,target,paid)
            previews.append({'target':target,'available':True,'text':text[:3900]})
        except (ContractDenied,PermissionError):
            previews.append({'target':target,'available':False,'text':'Current authorized live access is unavailable. No listing or class record was retrieved.'})
        check()
    result={'local_authorized':True,'account':str(u.pk),'epoch':str(u.browser_security_epoch),
            'paid':paid,'core_policy_revision':revision,'usage':usage}
    if live:result['live_previews']=previews
    if knowledge is not None:result['knowledge_digest']=knowledge
    if publication is not None and not publication():raise PermissionError('Local publication scope changed')
    from .capacity_m27b import sampled_logical_metric
    sampled_logical_metric('paid_academic' if paid else 'free_promo','local_authorized',request_id)
    return result


def turn(user,data,authorize,generate_authorize,request_id=None,*,action_scope=None,publication=None):
    if isinstance(data,dict) and data.get('action')=='local_turn':
        return local_turn(user,data,authorize,request_id,publication)
    from .reuse_rules_m35b import split_receipt
    data,reuse_receipt=split_receipt(data)
    if data.get('action') not in {'ask','generate'}:raise ValueError('Invalid chat turn')
    from .generation_safety_r128 import instruction_boundary
    instruction_boundary(data.get('question'))
    if not authorize():raise PermissionError('Account changed')
    from .access056 import decisions
    from .ai_quota_rules_m25b import require_request_id
    request_id=require_request_id(request_id)
    u=owner(user)
    initial_paid=bool(decisions(u)['paid_access'])
    from .chat_router_r161 import recovery_request, tutorial_request, focused_local_request
    if data['action']=='generate' and focused_local_request(data.get('question')):raise ValueError('Use the local summary or explanation depth action.')
    if data['action']=='generate' and tutorial_request(data.get('question')):raise ValueError('Use the local guided lesson; do not upload practice evidence.')
    if data['action']=='generate' and recovery_request(data.get('question')):raise ValueError('Use the local academic recovery review; do not upload private evidence.')
    # Public research is a deterministic, paid academic operation. Separate
    # explicit consent from model consent; never forward excerpts or history.
    from .academic_research_m39c import request as research_request, wants_research, enabled as research_enabled, research, GUIDE
    if wants_research(data.get('question')) or 'research_consent' in data:
        from .feature_gateway_r158 import generation_owner
        if data['action']!='ask':raise ValueError('Use the public research question format, not generation or excerpts.')
        if not set(data)<= {'action','question','previous','consent','research_consent'} or not {'action','question','previous'}<=set(data) or any(type(data[k]) is not bool for k in ('consent','research_consent') if k in data) or reuse_receipt is not None:
            raise ValueError('Invalid research request')
        if not isinstance(data['question'],str) or not 1<=len(data['question'].strip())<=300:raise ValueError('Invalid research question')
        parsed=research_request(data['question'])
        auth=authority(u)
        def current():
            if not authorize() or authority(owner(u))!=auth or not decisions(owner(u))['paid_access'] or generation_owner(u,'chat') is None:raise PermissionError('Research access changed')
        def result(text,usage):return {'answer':text,'intent':None,'destination':None,'premium':False,'generated':False,'usage':usage,'minutes':None}
        if not initial_paid or generation_owner(u,'chat') is None:
            if not authorize():raise PermissionError('Account changed')
            return result('Public academic research requires eligible Plus access. Authorized local documents remain available.',reserve(u,consume=False))
        current()
        if parsed is None:return result(GUIDE,reserve(u,consume=False))
        if data.get('research_consent') is not True:return result('Public research needs separate consent to send public search terms or a DOI to the approved source provider. No private documents or claim text are sent to that provider. '+GUIDE,reserve(u,consume=False))
        # R300: optional reviewed public snapshots, no network or model call. The
        # original paid public-research gate and explicit consent remain intact.
        from .academic_knowledge_store_r300 import registry_stamp, lookup as reviewed_lookup
        from django.utils import timezone
        stamp=registry_stamp(timezone.now()) if parsed[0]=='discover' else ()
        usage=None;answer=None
        if stamp:
            usage=reserve(u,request_id=request_id,payload=data);current()
            answer=reviewed_lookup(parsed[1]);current()
            if registry_stamp(timezone.now())!=stamp:raise PermissionError('Knowledge review changed')
        if answer is not None:
            current()
            if registry_stamp(timezone.now())!=stamp:raise PermissionError('Knowledge review changed')
            if publication is not None:publication.bind(lambda _user:registry_stamp(timezone.now())==stamp)
        else:
            if not research_enabled():return result('Public academic discovery is not enabled. No source was fetched. Use authorized local material or try later.',usage if usage is not None else reserve(u,consume=False))
            if usage is None:usage=reserve(u,request_id=request_id,payload=data)
            def recheck():
                current()
                if not research_enabled():raise PermissionError('Source approval withdrawn')
            answer=research(parsed,check=recheck);recheck()
        from .capacity_m27b import sampled_logical_metric
        sampled_logical_metric('paid_academic','backend_logical',request_id)
        return result(answer,usage)
    partial=''
    originally_ask=data['action']=='ask'
    # Legacy explicit general explanation/auto requests must also pass Logical
    # AI first. Explicit excerpts and specialty practice/assessment/visual
    # contracts retain their existing purpose and consent requirements.
    force_explain=False
    from .tutor_rules_r181 import requires_source,context_lookup
    context_read=False
    if (data['action']=='generate' and set(data)=={'action','excerpt','question','consent','mode'}
            and data['excerpt']=='' and data['consent'] is True and (data['mode'] in ('auto','explain') or data['mode']=='practice' and (requires_source(data['question']) or context_lookup(data['question']) is not None))):
        force_explain=data['mode']=='explain'
        context_read=requires_source(data['question']) or context_lookup(data['question']) is not None
        data={'action':'ask','question':data['question'],'previous':None,'consent':True}
    if data['action']=='ask':
        if set(data) not in ({'action','question','previous'},{'action','question','previous','consent'}) or ('consent' in data and type(data['consent']) is not bool):raise ValueError('Invalid chat fields')
        previous=data['previous']
        if isinstance(previous,list):
            from .capacity_m27b import current
            if len(previous)>current()[1]['context_plus' if decisions(u)['paid_access'] else 'context_free'] or any(not isinstance(v,str) or v not in ROUTES for v in previous):raise ValueError('Invalid conversation context')
            # Legacy clients sent a filtered list which could skip unrelated turns.
            # Multiple entries cannot prove immediate continuity.
            previous=previous[0] if len(previous)==1 else None
        decision=route(data['question'],previous,plus=initial_paid)
        if decision.get('composed_steps') is not None:
            if not originally_ask or reuse_receipt is not None:raise ValueError('Use a fresh read-only chat request for combined tasks.')
            return composed_turn(u,decision['composed_steps'],data,authorize,initial_paid,request_id)
        if decision.get('typed_action') is not None:
            from .academic_actions_m36b import prepare
            from .action_rules_m36b import FEATURES
            action=decision['typed_action'];auth=authority(u)
            usage=reserve(u,request_id=request_id,payload=data)
            prepared=None
            if (originally_ask or context_read and action['kind']=='notes_find') and reuse_receipt is None and FEATURES[action['kind']] in auth.features:
                try:prepared=prepare(u,action,auth,auth,action_scope)
                except (ContractDenied,ValueError):prepared=None
            if not authorize() or authority(owner(u))!=auth or bool(decisions(owner(u))['paid_access'])!=initial_paid:raise PermissionError('Action access changed')
            message=('Review the proposed change before confirming.' if prepared and 'confirmation' in prepared else
                     ('Checking your authorized local records. If no relevant passage is available, name the course title or topic, or optionally select a school PDF, notes or equation image. Nothing is uploaded automatically.' if action['kind']=='notes_find' else 'Checking your authorized local records.') if prepared and 'local_action' in prepared else
                     'Your record already has that value.' if prepared and prepared.get('already_current') else
                     ('No matching authorized record is available. Name the course title or topic, or optionally select relevant lecture notes, a school PDF or equation image. Nothing is uploaded automatically.' if action['kind']=='notes_find' else 'No unambiguous authorized record or action is available. Review the relevant feature. Nothing was changed.'))
            destination=({'notes_find':'notes','recall_find':'recall'}.get(action['kind']) if prepared and 'local_action' in prepared else None)
            from .capacity_m27b import sampled_logical_metric
            sampled_logical_metric('paid_academic' if initial_paid else 'free_promo','backend_logical',request_id)
            return {'answer':message,'intent':destination,'destination':destination,'premium':False,'generated':False,'usage':usage,'minutes':None,**(prepared or {})}
        if decision.get('academic_generation'):
            if not initial_paid:
                if reuse_receipt is not None or not originally_ask:
                    raise PermissionError('Free Campus AI is Logical-only.')
                usage=reserve(u,request_id=request_id,payload=data)
                if not authorize() or bool(decisions(owner(u))['paid_access'])!=initial_paid:raise PermissionError('Account changed')
                prefix=decision.get('partial','')
                text=(prefix+'\n\n' if prefix else '')+'I can work through this with your authorized academic notes or a more specific question. Generative explanations require eligible Plus access.'
                return {'answer':text,'intent':None,'destination':None,'premium':False,'generated':False,'generation_offer':False,'usage':usage,'minutes':None}
            if data.get('consent') is not True:
                usage=reserve(u,consume=False)
                if not authorize() or bool(decisions(owner(u))['paid_access'])!=initial_paid:raise PermissionError('Account changed')
                return {'answer':decision['text'],'intent':None,'destination':None,'premium':False,'generated':False,'generation_offer':True,'usage':usage,'minutes':None}
            # Same turn and authorization snapshot; the existing inference gateway
            # commits core+generation atomically. Do not reserve core beforehand.
            # Free's shared public adapter accepts explain/practice only; the
            # server selects that bounded mode rather than sending unsupported auto.
            unresolved=decision.get('unresolved_question',data['question'])
            partial=decision.get('partial','')
            from .tutor_rules_r181 import guided_request,attempt_request
            mode='explain' if force_explain else ('assess' if initial_paid and attempt_request(unresolved) else 'practice' if guided_request(unresolved) else 'auto' if initial_paid else ('practice' if re.search(r'\b(?:practice questions?|quiz|mcqs?|flashcards?)\b',unresolved,re.I) else 'explain'))
            data={'action':'generate','question':unresolved,'excerpt':'','mode':mode,'consent':True}
        else:
            usage=reserve(u,request_id=request_id,payload=data)
            intent=decision['intent'];dest=decision.get('destination');paid=intent in {'gigs','opportunities'}
            if not decision.get('tool'):
                text=decision['text']
                if paid and (intent not in authority(u).features or not decisions(u)['paid_access']):dest=None;intent=None;paid=False;text='This career feature requires eligible Plus access.'
            else:
                auth=authority(u);spec=TOOLS[decision['tool']]
                feature='cgpa' if intent=='cgpa' else spec.feature
                if feature not in auth.features or (paid and not decisions(u)['paid_access']):
                    text='This feature is unavailable under your current access policy.';dest=None;intent=None;paid=False
                else:
                    try:
                        tool=decision['tool']
                        if tool in ('academic.courses.read','academic.timetable.read','academic.planner.read'):
                            from .course_context_r183 import record_selector
                            selector=record_selector(data['question'])
                            assessment_only=tool=='academic.planner.read' and bool(re.search(r'\b(?:exams?|tests?|assessments?)\b',data['question'],re.I))
                            if selector is not None or assessment_only:
                                from .academic_assistant_r141 import scoped_record_read
                                result=scoped_record_read(tool,decision['args'],auth,auth,user=u,selector=selector,assessment_only=assessment_only)
                            else:result=deterministic(tool,decision['args'],auth,auth,user=u)
                        elif tool=='forecast.activity.read' and re.search(r'\b(?:enrolled (?:study )?(?:goals?|challenges?)|challenge goals?)\b',data['question'],re.I):
                            from .course_context_r183 import record_selector
                            if record_selector(data['question']) is not None:result={'text':'Enrolled challenges are account-wide, not verified course-specific goals.'}
                            else:
                                from .forecast_assistant_r150 import enrolled_goals
                                result=enrolled_goals(tool,decision['args'],auth,auth,user=u)
                        else:result=deterministic(tool,decision['args'],auth,auth,user=u)
                        text=display(result,data['question'])
                    except ContractDenied:
                        text='This feature or its current records are unavailable. Open the feature directly to review access.';dest=None;intent=None;paid=False
                    if authority(owner(u))!=auth:raise PermissionError('Access changed')
            if not authorize():raise PermissionError('Account changed')
            current=owner(u)
            if decisions(current)['paid_access']!=initial_paid:raise PermissionError('Academic access changed')
            if dest is not None:
                # Typed destinations use the same feature authority as their backing tool.
                entry=ROUTES.get(intent)
                feature=('cgpa' if intent=='cgpa' else TOOLS[entry[0]].feature) if entry else None
                if feature is None or feature not in authority(current).features:raise PermissionError('Destination access changed')
            if paid and (not decisions(current)['paid_access'] or intent not in authority(current).features):
                raise PermissionError('Premium access changed')
            from .capacity_m27b import sampled_logical_metric
            sampled_logical_metric('paid_academic' if initial_paid else 'free_promo','backend_logical',request_id)
            return {'answer':text,'intent':intent,'destination':dest,'premium':paid,'generated':False,'usage':usage,'minutes':decision.get('args',{}).get('minutes')}
    if set(data) not in ({'action','excerpt','question','consent','mode'},{'action','excerpt','question','consent','mode','progression'}):raise ValueError('Invalid generation fields')
    payload={k:v for k,v in data.items() if k!='action'}
    from .academic_generation_r90 import validate_request
    from .academic_assistant_views_r90 import run_paid
    if payload.get('excerpt')=='':
        from .tutor_rules_r181 import general_request
        general_request(payload,plus=bool(decisions(u)['paid_access']))
    else:validate_request(payload)
    # OWNER1: generation and verified reuse are paid-only at every admission.
    from .feature_gateway_r158 import generation_owner
    if not initial_paid:raise PermissionError('Free Campus AI is Logical-only.')
    plus=True
    origin='chat'
    def admitted():
        return bool(authorize() and decisions(owner(u))['paid_access'] and generation_owner(u,origin) is not None and generate_authorize())
    if not admitted():raise PermissionError('Current academic generation access required')
    result=run_paid(u.pk,admitted,payload,origin=origin,request_id=request_id,
                    **({'reuse_receipt':reuse_receipt} if reuse_receipt is not None else {}),
                    **({'allow_reuse':False} if partial else {}))
    if result is None:raise ValueError('Selected material is not eligible for generation.')
    if result.get('reuse_approved') is True:
        if partial or not admitted():raise PermissionError('Access changed')
        usage=reserve(owner(u),consume=False)
        if not admitted():raise PermissionError('Access changed')
        return {**result,'generation_tier':'plus' if plus else 'free','usage':usage}
    if partial:
        # Keep verified arithmetic visibly separate from the unverified draft.
        result={**result,'answer':(partial+'\n\nUnverified academic explanation:\n'+result['answer'])[:3400]}
    if not admitted():raise PermissionError('Access changed')
    usage=reserve(owner(u),consume=False)
    if not admitted():raise PermissionError('Access changed')
    return {**{k:result[k] for k in ('answer','evidence','practice_question','source_sha256','evidence_start','source_kind','drawing','practice_items','formative_feedback','reuse_receipt','context_clarification') if k in result},'intent':None,'destination':None,'premium':False,'generated':True,'verified':False,'generation_tier':'plus' if plus else 'free','usage':usage}
