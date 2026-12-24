"""Owner reviewed, course-enrolled, online-only question catalogue.
No answer keys in catalogue response, no public scraping, no cash evidence.
"""
import json
import time
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import F
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from cwic.access056 import allowed
from cwic.models import AcademicCourse, CourseEnrollment, OwnerMFA
from cwic.owner_mfa055d import verified
from .models import InstitutionalQuestionM02 as Question, InstitutionalQuestionEventM02 as Event
from .owner_views056 import owner
from .question_rules_m02 import validate_question, validate_answers, text
from .assessment_guard_r147 import require_inactive
from .assessment_rules_r147 import selection
from .remote_enforcement_m11_r36 import pending_required


def private(data, status=200):
    r = Response(data,status=status); r['Cache-Control']='private, no-store'; return r


def enrolled(user):
    return CourseEnrollment.objects.filter(member__user=user, member__verified=True, active=True,
        course__unit__university_id=F('member__unit__university_id')).values('course_id')


def eligible(request):
    user = request.user.__class__.objects.filter(pk=request.user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    return user if user and allowed(user,'questions') and not pending_required(user,{'terms','privacy'}) else None


def require_user(user, *, locked=False):
    qs=user.__class__.objects
    if locked:qs=qs.select_for_update()
    user=qs.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if not user or not allowed(user,'questions') or pending_required(user,{'terms','privacy'}):raise PermissionError('Academic access unavailable.')
    require_inactive(user)
    return user


def visible(user):
    return Question.objects.filter(state='published', course_id__in=enrolled(user)).select_related('course')


def public(q):
    return {'id':q.pk,'course_id':q.course_id,'course_code':q.course.code,'course_name':q.course.title,
            'topic':q.topic,'question':q.question,'options':q.options,'source':q.source}


@transaction.atomic
def page(user,course=0,after=0,limit=10,mode='practice'):
    user=require_user(user,locked=True)
    limit=selection(mode,limit)
    from cwic.access056 import decisions
    paid=bool(decisions(user)['paid_access'])
    if mode=='sample':
        from .academic_quota_m24 import current,window
        from .models import AcademicUsageM24
        from django.db.models import Sum
        now=timezone.now()
        if not paid:
            start,_=window('past_questions',now)
            used=AcademicUsageM24.objects.filter(user=user,feature='past_questions',window_start=start).aggregate(n=Sum('amount'))['n'] or 0
            limit=min(limit,max(0,current()[1]['past_questions']-used))
        if not limit:return {'courses':[],'questions':[],'next_after':None},[]
    if type(course) is not int or type(after) is not int or not 0<=course<=2**63-1 or not 0<=after<=2**63-1:raise ValueError('Invalid catalogue filter.')
    courses=list(AcademicCourse.objects.filter(pk__in=enrolled(user)).order_by('code','pk').values('id','code','title','session')[:200])
    qs=visible(user).filter(pk__gt=after)
    if course:qs=qs.filter(course_id=course)
    rows=list(qs.order_by('pk')[:limit+1]); current=rows[:limit]
    current_user=require_user(user,locked=True)
    if mode=='sample' and bool(decisions(current_user)['paid_access'])!=paid:raise PermissionError('Academic access changed')
    return {'courses':courses,'questions':[public(q) for q in current], 'next_after':current[-1].pk if len(rows)>limit else None},current


def fingerprint(rows):
    # Keyed witness includes the answer and explanation without exposing either.
    from django.utils.crypto import salted_hmac
    payload=[[q.pk,q.course_id,q.topic,q.question,q.options,q.correct_index,q.explanation,q.source,q.state,q.permission_evidence_sha256] for q in rows]
    return salted_hmac('cw.practice.witness.r147',json.dumps(payload,ensure_ascii=True,separators=(',',':')),algorithm='sha256').hexdigest()


@transaction.atomic
def score_shared(user,ids,answers,*,mode='practice',witness=None):
    user=require_user(user,locked=True)
    ids,answers=validate_answers(ids,answers)
    if len(ids)>selection(mode,len(ids)):raise ValueError('Sample limit exceeded.')
    rows={q.pk:q for q in visible(user).select_for_update().filter(pk__in=ids).order_by('pk')}
    if set(rows)!=set(ids):raise ValueError('One or more questions are no longer available.')
    if witness is not None and fingerprint([rows[pk] for pk in ids])!=witness:raise ValueError('Question selection changed; reload.')
    results=[]
    for pk in ids:
        q=rows[pk];chosen=answers.get(str(pk))
        results.append({**public(q),'chosen_index':chosen,'correct_index':q.correct_index,'correct':chosen==q.correct_index,'explanation':q.explanation})
    from .academic_quota_m24 import consume
    payload={'ids':ids,'answers':answers}
    quota=consume(user,'past_questions',payload,len(ids),required_feature='questions')
    if mode=='mock':consume(user,'mock',payload,1,required_feature='questions')
    require_user(user,locked=True)
    return {'total':len(results),'correct':sum(r['correct'] for r in results),'results':results,'quota':quota}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def catalogue(request):
    user=eligible(request)
    if not user:return private({'detail':'Academic access unavailable.'},403)
    try:
        course=int(request.query_params.get('course',0));after=int(request.query_params.get('after',0))
        data,_=page(user,course,after)
    except PermissionError:return private({'detail':'Academic access unavailable during assessment or policy restriction.'},403)
    except (ValueError,TypeError,OverflowError):return private({'detail':'Invalid catalogue filter.'},400)
    try:require_user(user)
    except PermissionError:return private({'detail':'Academic access changed.'},403)
    return private(data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def score(request):
    from .academic_quota_m24 import QuotaExceeded
    try:
        data=score_shared(request.user,request.data.get('ids'),request.data.get('answers'))
    except QuotaExceeded as e:return private({'detail':str(e),'code':'free_quota_exhausted'},429)
    except PermissionError:return private({'detail':'Academic access unavailable.'},403)
    except (ValueError,TypeError,AttributeError) as exc:return private({'detail':'Invalid or unavailable mock answers.'},409 if 'no longer available' in str(exc) else 400)
    try:require_user(request.user)
    except PermissionError:
        transaction.set_rollback(True);return private({'detail':'Academic access changed.'},403)
    return private(data)


@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def manage(request):
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not request.is_secure() or not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:
            return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            action=request.POST.get('action')
            with transaction.atomic():
                if action=='import':
                    payload=request.POST.get('questions','')
                    if len(payload)>240000:raise ValueError('Import too large')
                    raw=json.loads(payload)
                    if not isinstance(raw,list) or not 1<=len(raw)<=40:raise ValueError('Select 1–40 questions')
                    course=AcademicCourse.objects.get(pk=int(request.POST['course']))
                    for item in raw:
                        q=Question.objects.create(course=course,created_by=request.user,**validate_question(item))
                        Event.objects.create(question=q,actor=request.user,action='draft',note='Owner imported permission-attributed content')
                    notice=f'{len(raw)} drafts imported; nothing published.'
                elif action in {'publish','revoke'}:
                    from . import campaigns_r64 as campaigns,integrity_r151 as integrity
                    campaigns.lock()
                    q=Question.objects.select_for_update().get(pk=int(request.POST['id']))
                    note=text(request.POST.get('note'),500)
                    if action=='publish':
                        if q.state!='draft' or request.POST.get('attest')!='yes':raise ValueError('Review permission and answer before publishing')
                        integrity.assert_practice_publishable(q.question)
                        q.state='published'
                    else:
                        if q.state not in {'draft','published'}:raise ValueError('Already revoked')
                        q.state='revoked'
                    q.reviewed_by=request.user;q.reviewed_at=timezone.now()
                    q.save(update_fields=['state','reviewed_by','reviewed_at'])
                    Event.objects.create(question=q,actor=request.user,action=action,note=note)
                    notice='Question state recorded.'
                else:raise ValueError('Unknown action')
        except (ValueError,KeyError,TypeError,AcademicCourse.DoesNotExist,Question.DoesNotExist):notice='Request rejected. Verify course, content and permission evidence.'
    # Direct ID lookup makes revocation possible even for older published content.
    qs=Question.objects.select_related('course').order_by('-pk')
    lookup=request.GET.get('question','').strip()
    if lookup:
        try:
            pk=int(lookup)
            if not 1<=pk<=2**63-1:raise ValueError()
            qs=qs.filter(pk=pk)
        except (ValueError,OverflowError):qs=qs.none();notice='Invalid question ID.'
    return render(request,'accounts/question_catalogue_m02.html',{'notice':notice,'questions':qs[:100], 'courses':AcademicCourse.objects.order_by('code')[:200]})
