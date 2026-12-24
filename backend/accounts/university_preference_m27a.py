"""Minimal canonical self-declared preference; never an academic authorization."""
from django.db import transaction
from cwic.models import University
from .models import StudentProfile, StudentUser
from .university_ad_pricing_m27a import canonical_ids, validate_snapshot, matches


def student_match(user, data):
    q = validate_snapshot(data)
    if q is None:
        return False
    selected = StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id', flat=True).first()
    from cwic.canonical_registry_r177 import same_selection
    return same_selection(selected,q['university_ids'])


def selection(user, query=''):
    from cwic.canonical_registry_r177 import canonical
    rows = University.objects.exclude(registry_metadata__has_key='merged_into_r177')
    current = StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    current=canonical(current)
    from cwic.institution_registry_rules_r174 import normalize
    needle=normalize(query[:120])
    choices=[]
    for row in rows.order_by('name','pk').values('id','name','code','registry_metadata')[:1000]:
        metadata=row['registry_metadata'] or {}
        values=[row['name'],row['code'],metadata.get('abbreviation',''),*metadata.get('aliases',[])]
        if needle and not any(needle in normalize(v) for v in values):continue
        choices.append({'id':row['id'],'name':row['name'],'abbreviation':metadata.get('abbreviation',''),'kind':metadata.get('kind'),'state':metadata.get('state')})
    if current is not None and not any(row['id']==current for row in choices):
        choices.extend(University.objects.filter(pk=current).values('id','name'))
    return {'selected_university_id':current, 'universities':choices, 'self_declared':True}


@transaction.atomic
def set_selection(user, value):
    actor = StudentUser.objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if actor is None:
        raise PermissionError('Active student account required')
    if value is not None:
        canonical_ids([value])
        if not University.objects.filter(pk=value).exists():
            raise ValueError('Unknown university')
        from cwic.canonical_registry_r177 import canonical
        value=canonical(value)
    profile,_=StudentProfile.objects.select_for_update().get_or_create(user=actor)
    if profile.selected_university_id != value:
        profile.selected_university_id=value
        profile.save(update_fields=['selected_university','updated_at'])
    return profile.selected_university_id
