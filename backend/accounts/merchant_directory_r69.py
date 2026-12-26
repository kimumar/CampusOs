"""Owner-reviewed, opt-in public directory using the existing commercial registry."""
from django.db import transaction
from .models import StudentUser
from cwic.models import University, AcademicMembership
from cwic.finance055k import source_evidence
from .business_m09 import owner
from . import campaigns_r64 as svc
from .merchant_directory_rules_r69 import profile, visible


@transaction.atomic
def publish(actor, identity, expected, partner_revision, description, location, contact, university, enabled, evidence):
    owner(actor);svc.lock()
    partner=svc.latest('partner',identity)
    if (not partner or partner.pk!=partner_revision or partner.payload['state']!='approved'
            or not StudentUser.objects.filter(pk=identity,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists()):
        raise ValueError('Current verified merchant required')
    old=svc.latest('directory',identity);svc.require_revision(old,expected)
    withdrawn=bool(old and old.payload.get('state')=='withdrawn')
    request=svc.latest('directory_request',identity)
    withdrawn=withdrawn or bool(request and request.payload.get('state')=='withdrawn')
    if withdrawn and enabled:raise ValueError('Merchant must provide fresh consent through the merchant portal')
    data=profile(description,location,contact,university,enabled)
    if university is not None and not University.objects.filter(pk=university).exists():
        raise ValueError('Unknown university')
    source_evidence(evidence)
    return svc.append('directory',identity,{**data,'partner_revision':partner.pk,'consent_evidence':evidence,**({'state':'withdrawn'} if withdrawn else {})},actor)


def directory(user,limit=None):
    from .commercial_availability_m27c import enabled
    from .models import StudentProfile
    from .remote_enforcement_m11_r36 import fresh_content_state
    if not enabled('student_deals') or fresh_content_state(user,'connect') is None:return []
    selected=StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    if selected is None:
        m = AcademicMembership.objects.filter(user=user, verified=True).select_related('unit__university').first()
        if m and m.unit and m.unit.university_id:
            selected = m.unit.university_id
    if limit is not None and (type(limit) is not int or not 1<=limit<=40):raise ValueError('Invalid directory limit')
    from cwic.canonical_registry_r177 import equivalence
    universities=equivalence(selected)
    result=[]
    for row in svc.rows('directory',limit=200):
        data=row.payload;partner=svc.latest('partner',data['identity'])
        if (partner and visible(data,partner.payload,partner.pk,universities)
                and StudentUser.objects.filter(pk=data['identity'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists()):
            result.append({'name':partner.payload['name'],'description':data['description'],
                           'location':data['location'],'contact':data['contact']})
            if limit is not None and len(result)>=limit:break
    if not enabled('student_deals') or fresh_content_state(user,'connect') is None:return []
    prof_selected=StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    if prof_selected is not None and prof_selected!=selected:return []
    return sorted(result,key=lambda item:item['name'].casefold())
