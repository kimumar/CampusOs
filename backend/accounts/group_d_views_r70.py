"""Authenticated Group D endpoints; owner review requires fresh MFA."""
import json
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden,HttpResponse,Http404
from django.core.exceptions import ObjectDoesNotExist
from django.shortcuts import render,redirect
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods,require_GET
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.models import University
from cwic.access056 import allowed
from .remote_enforcement_m11_r36 import pending_required
from .business_views_m09 import fresh,exact_int
from .owner_views056 import owner
from .campaign_views_r64 import ERRORS
from . import group_d_r70 as d, campaigns_r64 as svc, campaign_delivery_r65 as delivery
from .group_d_rules_r70 import TYPES,MODES
from . import championship_r101 as championship, coding_r149 as coding, integrity_r151 as integrity

from .placement_rules_m27b import HOSTS

def account(user):
    return user.is_active and user.email_verified and not user.is_staff and not user.is_superuser and not pending_required(user,{'terms','privacy'})

@never_cache
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def placement(request):
    user=request.user
    from .remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(user,'account') is None:return Response({'detail':'Unavailable'},status=403)
    p=request.data
    if p.get('action')=='availability':
        from .commercial_availability_m27c import current
        return Response({'availability':current()[1]})
    if not d.placements_enabled():return Response({'promotion':None})
    host=p.get('placement')
    if host not in HOSTS:return Response({'detail':'Unknown placement'},status=400)
    try:
        if p.get('action')=='browse':return Response({'listings':delivery.voluntary_listings(user,host)})
        if p.get('action')=='view':
            from .placement_rules_m27b import visit_id
            return Response({'promotion':delivery.serve(user,host,visit_id(p.get('visit')))})
        if p.get('action')=='impression':return Response({'recorded':bool(delivery.view(user,p.get('token'),placement=host))})
        if p.get('action') in ('internal_impression','internal_click'):
            return Response({'recorded':bool(delivery.internal_interaction(user,p.get('token'),host,viewed=p.get('action')=='internal_impression'))})
        if p.get('action')=='cta':return Response({'url':delivery.cta(user,p.get('token'),host,p.get('field'))})
        if p.get('action')=='click':
            row=delivery.click(user,p.get('token'),placement=host)
            return Response({'recorded':bool(row)})
    except ERRORS:return Response({'detail':'Promotion unavailable'},status=400)
    return Response({'detail':'Unknown action'},status=400)

@never_cache
@login_required(login_url='/join/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def merchant(request):
    u=request.user;uid=str(u.pk);notice=''
    if request.method=='POST':
        p=request.POST
        try:
            if p['action']=='withdraw_listing':d.withdraw(u)
            elif p['action']=='withdraw_deal':d.withdraw_deal(u,p['identity'],exact_int(p['expected']))
            else:
                if not account(u):raise PermissionError('Verified account and legal consent required')
                if p['action']=='listing':d.listing(u,exact_int(p['expected']),p['description'],p['location'],p['contact'],exact_int(p['university']) if p.get('university') else None,p.get('consent')=='yes')
                elif p['action']=='deal':d.submit_deal(u,p.get('identity',''),exact_int(p['expected']),p['title'],p['description'],p['terms'],parse_datetime(p['ends_at']))
                else:raise ValueError('Unknown action')
            return redirect('cw_merchant_d70')
        except ERRORS:notice='Request rejected. Check verification, revision and offer details.'
    return render(request,'accounts/group_d_merchant_r70.html',{'notice':notice,'partner':svc.partner(u),'listing':svc.latest('directory_request',uid),'published':svc.latest('directory',uid),'deals':svc.rows('deal',partner_id=uid,limit=200),'universities':University.objects.order_by('name')})

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        p=request.POST;a=request.user
        try:
            action=p['action'];cid=p.get('identity','')
            if action=='listing':
                if p['decision'] not in ('approve','reject'):raise ValueError('Unknown review')
                d.review_listing(a,cid,exact_int(p['expected']),p['decision']=='approve')
            elif action=='deal':d.review_deal(a,cid,exact_int(p['expected']),p['decision'])
            elif action=='configure':d.configure(a,cid,exact_int(p['expected']),kind=p['kind'],mode=p['mode'],maximum=exact_int(p['maximum']),minimum=exact_int(p['minimum']),limit=exact_int(p['limit']),criteria=p['criteria'],cash=exact_int(p['cash']),prize_pools=json.loads(p['position_pools']) if p.get('position_pools','').strip() else None,noncash=p.get('noncash',''),rules_digest=p['rules_digest'],attested=p.get('attested')=='yes')
            elif action=='integrity_configure':integrity.configure(a,cid,championship=p.get('championship')=='yes',qualification_for=p.get('qualification_for','').strip(),review_digest=p['review_digest'])
            elif action=='integrity_recover':integrity.approve_recovery(a,cid,p['recovery'],p['review_digest'],p['reason'])
            elif action=='integrity_accommodate':integrity.accommodate(a,cid,p['entrant'],p['reason'],p['review_digest'])
            elif action=='integrity_hold_final':d.hold_final(a,cid,exact_int(p['expected']),p['reason'],p['review_digest'])
            elif action=='coding_configure':
                if len(p['rubric'])>5000 or len(p['outputs'])>25000:raise ValueError('Coding policy too large')
                coding.configure(a,cid,exact_int(p['expected']),p['review_digest'],prompt=p['prompt'],language=p['language'],rubric=json.loads(p['rubric']),outputs=json.loads(p['outputs']),duration=exact_int(p['duration']),appeal_hours=exact_int(p['appeal_hours']),judges=[p['judge1'],p['judge2']],arbiter=p['arbiter'])
            elif action=='coding_appeal_review':coding.resolve_appeal(a,cid,p['appeal'],p['reason'],p['review_digest'],json.loads(p['values']))
            elif action=='timed_configure':
                raw=p.get('alternatives','').strip()
                if len(raw)>300000 or len(p['questions'])>100000:raise ValueError('Question forms too large')
                championship.configure(a,cid,exact_int(p['expected']),json.loads(p['questions']),exact_int(p['duration']),exact_int(p['appeal_hours']),exact_int(p['team_size']),p['review_digest'],p.get('qualification_campaign','').strip(),json.loads(raw) if raw else None,p.get('variant_review_digest',''))
            elif action=='timed_appeal_review':championship.resolve(a,cid,p['appeal'],p['reason'],p['review_digest'])
            elif action=='team':d.team(a,cid,p['label'])
            elif action=='score':
                from cwic.evidence053 import capture
                upload=request.FILES.get('review_file');digest=capture(a,upload) if upload else p.get('review_digest','')
                d.review(a,cid,exact_int(p['submission']),exact_int(p['expected']),exact_int(p['points']),p['reason'],digest,p.get('attested')=='yes')
            elif action=='disqualify':d.disqualify(a,cid,p['entrant'],p['reason'],p['review_digest'])
            elif action=='finalize':d.finalize(a,cid)
            elif action=='cancel':d.cancel(a,cid,p['reason'],p['review_digest'])
            else:raise ValueError('Unknown action')
            return redirect('cw_owner_d70')
        except ERRORS:notice='Operation rejected. Check current revision, evidence, funding and schedule.'
    draft_id=None
    if request.GET.get('draft'):
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required')
        try:
            from .owner_review_r178 import private_draft
            draft_id=private_draft(request.user,exact_int(request.GET['draft']),'competition_draft').pk
        except (ValueError,TypeError,KeyError):return HttpResponseForbidden('Draft unavailable')
    challenges=[]
    for c in svc.rows('campaign',limit=200):
        if c.payload['terms']['kind']!='challenge':continue
        cid=c.payload['identity'];config=svc.latest('competition',cid)
        try:
            final=d.checked_final(cid);score_map=d.scores(cid);board=final.payload['board'] if final else (d.standings(cid) if config and not svc.latest('coding_plan',cid) else [])
        except ERRORS:final=None;score_map={};board=[];notice='A competition has conflicting evidence; review its source before activation.'
        challenges.append({'campaign':c,'config':config,'integrity_policy':svc.latest('integrity_policy_r151',cid),'recovery_requests':list(d.events('integrity_recovery_request_r154',cid).order_by('-pk')[:100]),'raw_final':svc.latest('final_result',cid),'teams':list(d.events('competition_team',cid)),'submissions':[{'row':e,'score':score_map.get(e.pk)} for e in d.events('submission',cid)],'board':board,'entrants':list(d.events('entrant',cid)),'final':final,'position_pools_json':json.dumps(config.payload['position_pools']) if config and 'position_pools' in config.payload else '', 'allocations':d.final_allocations(final.payload) if final else {},'coding_plan':svc.latest('coding_plan',cid),'coding_appeals':[{'row':row,'review':svc.latest('coding_appeal_resolution',row.payload['identity'])} for row in d.events('coding_appeal',cid)[:100]],'timed_plan':svc.latest('timed_plan',cid),'timed_appeals':[{'row':row,'review':svc.latest('timed_appeal_review',row.payload['identity'])} for row in d.events('timed_appeal',cid)]})
    if draft_id:
        from .owner_review_r178 import competition_context
        for item in challenges:
            try:item['preparation']=competition_context(request.user,draft_id,item['campaign'])
            except (ValueError,TypeError,KeyError):pass
        if not any(item.get('preparation') for item in challenges):notice='No approved future challenge matches this draft scope and schedule. Prepare the reviewed commercial campaign first.'
    certificate=None
    code=request.GET.get('certificate','')
    if code and fresh(request) and code.startswith('CW-D-') and len(code)==37:
        e=svc.latest('entrant',code[5:])
        try:final=d.awardable_final(e.payload['campaign']) if e else None
        except ERRORS:final=None;notice='Certificate evidence conflict; independent review required.'
        if final:
            proof=d.achievement(e.payload['campaign'],e,final)
            if proof:certificate={**proof,'label':e.payload['label'],'entrant':e.payload['entrant']}
    return render(request,'accounts/group_d_owner_r70.html',{'notice':notice,'certificate':certificate,'certificate_query':code,'listings':svc.rows('directory_request',limit=200),'deals':svc.rows('deal',limit=500),'challenges':challenges,'types':TYPES,'modes':MODES,'coding_languages':coding.rules.LANGUAGES,'enabled':d.enabled()})


def student_challenge(user,c):
    cid=c.payload['identity'];r=svc.latest('competition',cid)
    if not r:return None
    try:r=d.configured(cid)
    except ERRORS:return None
    try:membership=d.eligible(user,c)
    except (ValueError,PermissionError):return None
    now=timezone.now();start=parse_datetime(c.payload['starts_at']);end=parse_datetime(c.payload['ends_at']);uid=str(user.pk)
    entry=d.events('entrant',cid).filter(payload__entrant=uid).first();final,held=d.display_final(cid)
    if not entry and not final and not held and (not d.enabled() or not d.accepting(c) or now>=end):return None
    # Public results omit raw account IDs, evidence, and the private winner list.
    from .competition_enrollment_r144 import funding_current,options
    try:funded=funding_current(c,r)
    except ERRORS:funded=False
    if not entry and not final and not held and not funded:return None
    timed_plan=championship.plan(cid);championship.verify_qualification(timed_plan)
    enrollment=options(c,r,membership,timed_plan,uid,entry,now,funded,bool(final or held))
    coding_plan=coding.plan(cid)
    from .integrity_r151 import is_protected
    board=((final or held).payload['board'] if final or held else ([] if (coding_plan and not is_protected(cid)) or ((coding_plan or timed_plan) and now<end) else d.standings(cid)));rows=[{k:x[k] for k in ('label','rank','numerator','denominator','members')} for x in board]
    result={'id':cid,'title':c.payload['title'],'description':c.payload['copy'],'kind':r.payload['kind'],'mode':r.payload['mode'],'criteria':r.payload['criteria'],'cash_kobo':r.payload['cash'],'noncash':r.payload['noncash'],'starts_at':start.isoformat(),'ends_at':end.isoformat(),'joined':bool(entry),'can_join':enrollment['can_join'],'integrity':enrollment['integrity'],'can_submit':d.enabled() and funded and bool(entry) and entry.payload['unit']==membership.unit_id and not final and d.accepting(c) and start<=now<end and not d.events('disqualification',cid).filter(payload__entrant=uid).exists(),'teams':enrollment['teams'],'leaderboard':rows,'final':bool(final),'integrity_hold':bool(held),'cancelled':bool(final and final.payload.get('cancelled')),'cancellation_reason':final.payload.get('reason','') if final else '', 'certificate':None}
    timed=championship.student_state(cid,uid)
    if timed:
        result['timed']=timed;result['can_submit']=False
        timed['qualification_required']=bool(timed_plan.payload.get('qualification'))
        timed['qualified']=championship.qualifies(timed_plan,uid,membership.unit.university_id)
        if not timed['qualified']:result['can_join']=False
        if now<end and not final:result['leaderboard']=[]
        timed['can_start']=bool(entry and d.enabled() and funded and d.accepting(c) and not final and timed['qualified'] and timed['can_start'] and entry.payload['unit']==membership.unit_id and not d.events('disqualification',cid).filter(payload__entrant=uid).exists())
        timed['can_appeal']=bool(entry and d.enabled() and not final and timed['qualified'] and timed['can_appeal'] and entry.payload['unit']==membership.unit_id and not d.events('disqualification',cid).filter(payload__entrant=uid).exists())
    if coding_plan:
        result['can_submit']=False
        if entry and entry.payload['unit']==membership.unit_id and not d.events('disqualification',cid).filter(payload__entrant=uid).exists():
            status=coding.status(cid,uid);status['can_start']=bool(status['can_start'] and d.enabled() and funded and d.accepting(c) and not final);result['coding']=status
    if 'position_pools' in r.payload:
        result['position_pools_kobo']=r.payload['position_pools']
        result['prize_terms']='Ties share the combined occupied position pools, then equally among positively scoring members. Remainder kobo follow stable identifier order. Cash paid manually only after approval.'
    if final and entry:
        result['my_cash_award_kobo']=d.final_allocations(final.payload).get(uid,0)
    if entry:
        from .finalist_r153 import status as finalist_status
        result['finalist_verification']=finalist_status(cid,uid)
        result['my_group']=entry.payload['label'];reviews=d.scores(cid)
        result['my_submissions']=[{'id':e.pk,'day':e.payload['day'],'description':e.payload['description'],'points':reviews[e.pk].payload['points'] if e.pk in reviews else None,'reason':reviews[e.pk].payload['reason'] if e.pk in reviews else ''} for e in d.events('submission',cid).filter(payload__entrant=uid).order_by('-pk')]
        excluded=d.events('disqualification',cid).filter(payload__entrant=uid).first();result['disqualification']=excluded.payload['reason'] if excluded else None
    if final and entry:
        result['certificate']=d.achievement(cid,entry,final)
    return result

@never_cache
@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def competitions(request):
    u=request.user
    from .remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(u,'connect') is None:return Response({'detail':'Verified campus access required'},status=403)
    if request.method=='POST':
        if not d.enabled():return Response({'detail':'Sponsored competitions unavailable'},status=403)
        p=request.data
        try:
            if p.get('action')=='join':d.join(u,p['id'],p.get('team',''),integrity_ack=p.get('integrity_ack',''))
            elif p.get('action')=='submit':d.submit(u,p['id'],p['description'],p.get('encoded',''))
            elif p.get('action')=='finalist_appeal':
                from .finalist_r153 import appeal
                appeal(u,p['id'],p['case'],p['reason'])
            elif p.get('action')=='finalist_ack':
                from cwic.trust052 import action_reauth,active_action_session,reauth_still_linked
                from .finalist_r153 import acknowledge
                proof=action_reauth(request)
                if not active_action_session(request,u) or not reauth_still_linked(u,proof):raise PermissionError('Fresh trusted session required')
                acknowledge(u,p['id'],p['case'],integrity.client_binding(request))
            elif p.get('action')=='integrity_recovery_request':
                row=integrity.request_recovery(u,p['id'],integrity.client_binding(request))
                return Response({'requested':True,'recovery':row.payload['identity']})
            elif p.get('action')=='integrity_event':return Response(integrity.advisory(u,p['id'],p['attempt'],p['event'],p['event_id'],integrity.client_binding(request)))
            elif p.get('action')=='coding_start':return Response({'coding_assessment':coding.start(u,p['id'],integrity.client_binding(request))})
            elif p.get('action')=='coding_submit':return Response(coding.submit(u,p['id'],p['attempt'],p['source'],p['answers'],integrity.client_binding(request)))
            elif p.get('action')=='coding_appeal':coding.appeal(u,p['id'],p['reason'])
            elif p.get('action')=='timed_start':return Response({'assessment':championship.start(u,p['id'],integrity.client_binding(request))})
            elif p.get('action')=='timed_submit':return Response(championship.submit(u,p['id'],p['attempt'],p['answers'],integrity.client_binding(request)))
            elif p.get('action')=='timed_appeal':championship.appeal(u,p['id'],p['reason'])
            else:raise ValueError('Unknown action')
        except ERRORS:return Response({'detail':'Challenge action rejected. Check schedule, eligibility and evidence.'},status=400)
    try:offset=exact_int(request.query_params.get('offset','0'))
    except ERRORS:return Response({'detail':'Invalid page'},status=400)
    if offset>500:return Response({'detail':'Invalid page'},status=400)
    rows=[];next_offset=None
    if d.enabled() or svc.rows('final_result',limit=1):
        candidates=[c for c in svc.rows('campaign',limit=500) if c.payload['terms']['kind']=='challenge' and (d.enabled() or svc.latest('final_result',c.payload['identity']))]
        for i,c in enumerate(candidates[offset:],offset):
            if c.payload['terms']['kind']!='challenge':continue
            try:result=student_challenge(u,c)
            except ERRORS:continue  # Conflicting evidence is not a publishable result.
            if result:rows.append(result)
            if len(rows)>=10:
                next_offset=i+1 if i+1<len(candidates) else None;break
    if fresh_content_state(u,'connect') is None:return Response(status=403)
    return Response({'challenges':rows,'enabled':d.enabled(),'next_offset':next_offset})


@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def proof_download(request,submission):
    if not owner(request) or not fresh(request):return HttpResponseForbidden()
    from cwic.models import DomainEvent
    from .group_d_rules_r70 import proof
    import base64
    e=DomainEvent.objects.filter(pk=submission,kind=svc.PREFIX+'submission').first()
    if not e:raise Http404
    blob=svc.latest('competition_proof',e.payload['identity'])
    if not blob or blob.payload['entrant']!=e.payload['entrant'] or blob.payload['campaign']!=e.payload['campaign']:raise Http404
    try:data=proof(e.payload['description'],blob.payload['encoded'])
    except (ValueError,KeyError,TypeError):raise Http404
    if data['digest']!=e.payload['digest']:raise Http404
    response=HttpResponse(base64.b64decode(data['encoded']),content_type='application/octet-stream')
    response['Content-Disposition']=f'attachment; filename="challenge-proof-{submission}.{data["ext"]}"'
    response['X-Content-Type-Options']='nosniff';response['Cache-Control']='private, no-store'
    return response


@never_cache
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def placement_media(request,token,field):
    from django.http import FileResponse
    try:path=delivery.served_media(request.user,token,field)
    except (PermissionError,ValueError,KeyError,TypeError,OSError,ObjectDoesNotExist):raise Http404
    response=FileResponse(path.open('rb'),content_type='video/mp4' if field=='video' else 'image/jpeg')
    response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response
