"""Independent vacancy publication and recruitment eligibility over the existing Gigs pipeline."""
from datetime import timedelta
from hashlib import sha256
import re
from urllib.parse import urlsplit
from django.db import transaction
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.finance055k import source_evidence
from campus_gigs.models import JobOpportunity, JobSource, CareerCategory, JobCandidate
from campus_gigs.models036 import JobVerification036
from campus_gigs.safety036 import canonical, fingerprint, Transport, link_open, is_generic
from campus_gigs.semantics047 import assess, derived
from campus_gigs.policy import STATES
from .business_m09 import owner
from . import campaigns_r64 as svc
from .employer_rules_r73 import vacancy
from .employer_rules_r74 import publication_terms, approval_matches, official_listing_text

SOURCE='employer_submission_r74'

def source_name(partner_id):
    return 'Verified employer '+str(partner_id).replace('-','')


def _source_guard(partner_id,identity,now):
    from campus_gigs.models import SourceEvidence037
    source=JobSource.objects.filter(name=source_name(partner_id)).first()
    if source and (source.access_method!=SOURCE or not source.enabled or not source.distribution_permitted or SourceEvidence037.objects.filter(source=source,permission_expires__lte=now).exists()):
        raise ValueError('Publisher permission suspended or expired')
    if JobCandidate.objects.filter(source_name=source_name(partner_id),source_id=identity,review_status='rejected').exists():raise ValueError('Owner-rejected vacancy cannot be republished')
    return source


def _review_state(actor,identity,expected,evidence,attested,deadline,state,eligibility,compensation,category):
    from .group_f_r75 import activation_ready
    from .models import StudentUser
    owner(StudentUser.objects.get(pk=actor.pk))
    if not activation_ready() or not getattr(settings,'CW_GROUP_E_RELEASE_ACCEPTED',False):raise ValueError('Recruitment release not enabled')
    row=svc.latest('employer_vacancy',identity);svc.require_revision(row,expected)
    if not row or row.payload['state'] not in ('verified','published') or attested is not True:raise ValueError('Independent vacancy review required')
    p=row.payload;partner=svc.latest('partner',p['partner'])
    if not approval_matches(partner,row):raise ValueError('Employer approval changed; fresh independent review required')
    if not StudentUser.objects.filter(pk=p['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Employer account no longer eligible')
    source_evidence(evidence);now=timezone.now();publication_terms(p['arrangement'],state,eligibility,compensation,deadline,now,STATES)
    vacancy(p['title'],p['description'],p['url'],p['arrangement'])
    if is_generic(p['title']):raise ValueError('Specific current vacancy required')
    _source_guard(p['partner'],identity,now)
    category=CareerCategory.objects.get(slug=category)
    assessment=assess({'title':p['title'],'location':state or 'Nigeria','workplace_type':p['arrangement']},p['description'])
    if assessment['beginner']!='supported' or assessment['restricted'] or assessment['unpaid_signal'] or assessment['foreign_unpaid'] or (p['arrangement']=='remote' and assessment['nonremote_conflict']):raise ValueError('Vacancy fails independent eligibility screening')
    return row,partner,category,assessment,now


def _review_page(data,p,partner,state,deadline,now):
    from cwic.opportunity_semantics056 import fee_text,deadlines
    from campus_gigs.auto_rules import owner_blocked, explicitly_excludes_nigeria
    from campus_gigs.safety036 import pay_evidence
    if not link_open(data):raise ValueError('Application is closed')
    official=official_listing_text(data,p['title'])
    actual=assess({'title':p['title'],'location':state or 'Nigeria','workplace_type':p['arrangement']},official)
    if actual['beginner']=='excluded' or actual['restricted'] or actual['unpaid_signal'] or actual['foreign_unpaid'] or (p['arrangement']=='remote' and actual['nonremote_conflict']) or pay_evidence(p['title'],official)[0]=='unpaid':raise ValueError('Official page contradicts reviewed terms')
    observed,ambiguous=deadlines(official.splitlines())
    if ambiguous or any(d<=now or deadline>d for d,_ in observed):raise ValueError('Official deadline contradicts reviewed terms')
    combined=p['description']+'\n'+official
    if owner_blocked(partner.payload['name'],p['title']) or explicitly_excludes_nigeria(combined,state or 'Nigeria') or re.search(r'\b(application fee|registration fee to apply|pay to apply|recruitment fee)\b',fee_text(p['title']+' '+combined),re.I):raise ValueError('Blocked or fee-charging vacancy')


def publish(actor, identity, expected, evidence, attested, deadline, state, eligibility, compensation, category):
    # Existing source response credits are committed, so no network read is
    # permitted inside a rollbackable business transaction. Recheck all
    # authority and revision after retrieval under the existing writer fence.
    from accounts.optional_cost_r98 import require_optional_budget
    from campus_gigs.legacy_fence_r98 import fenced_atomic
    if not transaction.get_autocommit():raise ValueError('Publication requires a committed request')
    row,partner,_,_,now=_review_state(actor,identity,expected,evidence,attested,deadline,state,eligibility,compensation,category)
    p=row.payload;url=p['url'];host=urlsplit(url).hostname
    with transaction.atomic():require_optional_budget()
    data=Transport({host},budget=4,timeout=5,max_bytes=1000000).public_page(url,limit=1000000)
    _review_page(data,p,partner,state,deadline,timezone.now())
    from time import monotonic
    fetched=monotonic()
    with fenced_atomic():
        svc.lock()
        if monotonic()-fetched>60:raise ValueError('Review expired before publication')
        row,partner,category_obj,assessment,now=_review_state(actor,identity,expected,evidence,attested,deadline,state,eligibility,compensation,category)
        p=row.payload
        if p['url']!=url:raise ValueError('Official link changed')
        _review_page(data,p,partner,state,deadline,now)
        category=category_obj
        digest=sha256(canonical(url).encode()).hexdigest();prior=JobOpportunity.objects.filter(source__access_method=SOURCE,external_job_id=identity).first()
        if JobVerification036.objects.filter(canonical_hash=digest).exclude(job=prior).exists() or JobOpportunity.objects.filter(application_url=url).exclude(pk=prior.pk if prior else None).filter(active=True).exists() or JobOpportunity.objects.filter(application_url=url,reported_closed=True).exists():raise ValueError('Duplicate or closed vacancy')
        if prior and (prior.reported_closed or prior.source.name!=source_name(p['partner'])):raise ValueError('Closed or mismatched vacancy cannot be republished')
        source,created=JobSource.objects.select_for_update().get_or_create(name=source_name(p['partner']),defaults={'base_url':'https://'+host,'access_method':SOURCE})
        if source.access_method!=SOURCE:raise ValueError('Source identity conflict')
        if not created and (not source.enabled or not source.distribution_permitted):raise ValueError('Publisher permission suspended; independent source review required')
        if JobCandidate.objects.filter(source_name=source.name,source_id=identity,review_status='rejected').exists():raise ValueError('Owner-rejected vacancy cannot be republished')
        from campus_gigs.models import SourceEvidence037
        if SourceEvidence037.objects.filter(source=source,permission_expires__lte=now).exists():raise ValueError('Publisher permission expired')
        source.enabled=True;source.distribution_permitted=True;source.terms_checked_at=now;source.last_success=now;source.save(update_fields=['enabled','distribution_permitted','terms_checked_at','last_success'])
        job,_=JobOpportunity.objects.update_or_create(source=source,external_job_id=identity,defaults={'title':p['title'],'employer':partner.payload['name'],'description':p['description'],'arrangement':p['arrangement'],'state':state,'nigeria_eligible':eligibility=='confirmed','nigeria_eligibility_status':eligibility,'paid_confirmed':compensation=='paid','undergraduate_eligible':True,'compensation':'Employer-confirmed paid' if compensation=='paid' else 'Compensation not disclosed','application_url':url,'source_evidence':'Independent owner-reviewed employer vacancy; current official application page checked.','last_verified':now,'published_at':prior.published_at if prior else now,'deadline':deadline,'active':True})
        job.categories.set([category]);JobVerification036.objects.update_or_create(job=job,defaults={'canonical_hash':digest,'fingerprint':fingerprint(job.employer,job.title,state),'observed_at':now,'evidence':{'http_verified':True,'verification_method':'employer_review','compensation_status':compensation,'assessment047':derived(assessment),'application_url':url,'review_evidence':evidence,'official_page_sha256':sha256(data).hexdigest()}})
        return svc.append('employer_vacancy',identity,{**p,'state':'published','partner_revision':partner.pk,'job':job.pk,'publication_evidence':evidence,'deadline':deadline.isoformat()},actor)


def active_vacancy(identity,partner_id,now=None):
    from .group_f_r75 import activation_ready
    if not activation_ready() or not getattr(settings,'CW_GROUP_E_RELEASE_ACCEPTED',False):return None
    now=now or timezone.now();v=svc.latest('employer_vacancy',identity);partner=svc.latest('partner',partner_id)
    if not v or v.payload['state']!='published' or v.payload['partner']!=partner_id or not partner or partner.payload['state']!='approved' or partner.pk!=v.payload['partner_revision']:return None
    from .models import StudentUser
    if not StudentUser.objects.filter(pk=partner_id,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():return None
    from campus_gigs.policy import publication_catalogue
    return publication_catalogue(now).filter(pk=v.payload.get('job'),source__access_method=SOURCE,external_job_id=identity).first()


def require_campaign(data,now=None):
    job=active_vacancy(data.get('vacancy'),data['partner'],now)
    if not job or job.pk!=data.get('job') or parse_datetime(data['ends_at'])>job.deadline:raise ValueError('Current independently published vacancy required throughout campaign')
    return job


def deactivate(identity):
    JobOpportunity.objects.filter(source__access_method=SOURCE,external_job_id=identity).update(active=False,reported_closed=True)


def suspend_partner(identity):
    JobOpportunity.objects.filter(source__access_method=SOURCE,source__name='Verified employer '+identity.replace('-','')).update(active=False)


def current_publications(qs):
    """Only latest published vacancy + same current approved partner revision.
    Correlated text casts make JSON comparison consistent on SQLite/PostgreSQL;
    no per-listing Python or external verification calls on catalogue reads.
    """
    from django.db.models import CharField,OuterRef,Subquery,Exists,Q,Value
    from django.db.models.fields.json import KeyTextTransform
    from django.db.models.functions import Cast,Concat,Replace
    from cwic.models import DomainEvent
    partners=DomainEvent.objects.filter(kind=svc.PREFIX+'partner').annotate(
        identity_text=KeyTextTransform('identity','payload'),revision_text=Cast('pk',CharField()))
    newest_partner=partners.filter(identity_text=OuterRef('partner_text')).order_by('-pk')
    vacancies=DomainEvent.objects.filter(kind=svc.PREFIX+'employer_vacancy').annotate(
        identity_text=KeyTextTransform('identity','payload'),partner_text=KeyTextTransform('partner','payload'),
        job_text=Cast(KeyTextTransform('job','payload'),CharField()),partner_revision_text=Cast(KeyTextTransform('partner_revision','payload'),CharField()),url_text=KeyTextTransform('url','payload'),title_text=KeyTextTransform('title','payload'))
    latest=vacancies.filter(identity_text=OuterRef('identity_text')).order_by('-pk').values('pk')[:1]
    current=vacancies.filter(pk=Subquery(latest),payload__state='published',identity_text=OuterRef('external_job_id'),job_text=Cast(OuterRef('pk'),CharField()),url_text=OuterRef('application_url'),title_text=OuterRef('title')).annotate(
        current_partner_state=Subquery(newest_partner.annotate(state_text=KeyTextTransform('state','payload')).values('state_text')[:1]),
        current_partner_revision=Subquery(newest_partner.values('revision_text')[:1]),
        employer_label=Concat(Value('Verified employer '),Replace('partner_text',Value('-'),Value(''),output_field=CharField()),output_field=CharField()))
    from django.db.models import F
    current=current.filter(current_partner_state='approved',current_partner_revision=F('partner_revision_text'),employer_label=OuterRef('source__name'))
    return qs.filter(~Q(source__access_method=SOURCE)|Exists(current))
