"""Atomic additive registry import, explicitly reviewed by the server operator."""
from django.db import transaction
from .registry_rules055n import reviewed_rows
from .models import University,Department,AcademicUnit,AcademicCourse
from .services import record_event

@transaction.atomic
def apply_registry(raw,expected_digest):
    (code,name),rows,digest=reviewed_rows(raw)
    if digest!=expected_digest:raise ValueError('Reviewed document fingerprint changed')
    from .institution_registry_rules_r174 import normalize
    code_key,name_key=normalize(code),normalize(name)
    matches=[]
    for candidate in University.objects.select_for_update().all():
        meta=candidate.registry_metadata or {}
        values={normalize(v) for v in [candidate.code,candidate.name,candidate.registry_key or '',meta.get('abbreviation',''),*meta.get('aliases',[])] if v}
        if code_key in values or name_key in values:
            if name_key not in values:raise ValueError('Existing university conflict')
            matches.append(candidate)
    from .canonical_registry_r177 import canonical
    ids={canonical(candidate.pk) for candidate in matches}
    if len(ids)>1:raise ValueError('Ambiguous canonical institution')
    uni=University.objects.select_for_update().get(pk=ids.pop()) if ids else University.objects.create(code=code,name=name)
    created=0
    for dep,depname,faculty,course,title,session in rows:
        department,_=Department.objects.get_or_create(code=dep,defaults={'name':depname})
        if department.name!=depname:raise ValueError('Existing department conflict')
        unit,_=AcademicUnit.objects.get_or_create(university=uni,department=department,defaults={'faculty':faculty})
        if unit.faculty!=faculty:raise ValueError('Existing faculty conflict')
        item=AcademicCourse.objects.filter(unit=unit,code__iexact=course,session__iexact=session).first()
        if item is not None:
            if item.title!=title or item.code!=course or item.session!=session:raise ValueError('Existing course conflict')
        else:
            AcademicCourse.objects.create(unit=unit,code=course,title=title,session=session);created+=1
    record_event(key='registry055n:'+digest,kind='academic.registry.reviewed',payload={'university_id':uni.pk,'sha256':digest})
    return {'created_courses':created,'reviewed_courses':len(rows),'sha256':digest}
