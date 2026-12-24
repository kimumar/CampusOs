"""Initial Group E: append-only verified employer vacancy intake, not automatic publication."""
from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from cwic.finance055k import source_evidence
from . import campaigns_r64 as svc
from .business_m09 import owner
from .employer_rules_r73 import vacancy,transition
from .employer_rules_r74 import approval_matches

@transaction.atomic
def submit(actor,title,description,url,arrangement):
    from .models import StudentUser
    svc.lock();actor=StudentUser.objects.get(pk=actor.pk);svc.student_account(actor);partner=svc.partner(actor)
    if not partner or partner.payload['state']!='approved':raise PermissionError('Verified employer account required')
    from .remote_enforcement_m11_r36 import pending_required
    if pending_required(actor,{'terms','privacy'}):raise PermissionError('Current terms required')
    data=vacancy(title,description,url,arrangement)
    from campus_gigs.safety036 import canonical
    from cwic.models import DomainEvent
    from django.db.models import OuterRef,Subquery
    q=DomainEvent.objects.filter(kind=svc.PREFIX+'employer_vacancy')
    latest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    current=q.filter(pk=Subquery(latest),payload__partner=str(actor.pk),payload__state__in=('submitted','verified','published'))
    if current.filter(payload__state='submitted').count()>=10:raise ValueError('Pending vacancy review limit reached')
    # Bound active records independently of presentation pagination; never omit older pending records.
    if current.count()>=200:raise ValueError('Active vacancy limit reached; withdraw inactive listings first')
    if any(canonical(url)==canonical(data['url']) for url in current.values_list('payload__url',flat=True)):raise ValueError('Vacancy already submitted')
    return svc.append('employer_vacancy',uuid4().hex,{**data,'partner':str(actor.pk),'partner_revision':partner.pk,'state':'submitted'},actor)

@transaction.atomic
def review(actor,identity,expected,action,evidence,attested):
    from .models import StudentUser
    svc.lock();actor=StudentUser.objects.get(pk=actor.pk);owner(actor);row=svc.latest('employer_vacancy',identity);svc.require_revision(row,expected)
    if not row:raise ValueError('Unknown vacancy')
    data=row.payload;state=transition(data['state'],action)
    if attested is not True:raise ValueError('Independent employer and vacancy review required')
    source_evidence(evidence)
    partner=svc.latest('partner',data['partner'])
    if action in ('approve','reverify'):
        if action=='approve' and not approval_matches(partner,row):raise ValueError('Employer verification changed')
        if action=='reverify' and (not partner or partner.payload.get('state')!='approved' or approval_matches(partner,row)):raise ValueError('Fresh changed employer approval required')
        from .models import StudentUser
        if not StudentUser.objects.filter(pk=data['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Employer account no longer eligible')
    if action=='reverify':
        from campus_gigs.models import JobOpportunity
        from .employer_publication_r74 import SOURCE
        JobOpportunity.objects.filter(source__access_method=SOURCE,external_job_id=identity).update(active=False)
        data={**data,'partner_revision':partner.pk}
    if action=='revoke':
        from .employer_publication_r74 import deactivate
        deactivate(identity)
    return svc.append('employer_vacancy',identity,{**data,'state':state,'review_evidence':evidence,'reviewed_at':timezone.now().isoformat()},actor)


@transaction.atomic
def withdraw(actor,identity,expected):
    from .models import StudentUser
    svc.lock();actor=StudentUser.objects.get(pk=actor.pk);svc.student_account(actor);row=svc.latest('employer_vacancy',identity);svc.require_revision(row,expected)
    if not row or row.payload['partner']!=str(actor.pk):raise PermissionError('Own vacancy required')
    if row.payload['state'] not in ('submitted','verified','published'):raise ValueError('Vacancy already inactive')
    from .employer_publication_r74 import deactivate
    deactivate(identity)
    return svc.append('employer_vacancy',identity,{**row.payload,'state':'withdrawn','withdrawn_at':timezone.now().isoformat()},actor)
