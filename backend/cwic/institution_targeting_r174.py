"""One canonical affiliation filter. Academic authority is intentionally unrelated."""
from django.db.models import Q


def selected_id(user):
    from accounts.models import StudentProfile
    if not user or not getattr(user,'is_authenticated',False):return None
    return StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()


def matches_selection(qs, user):
    """Empty target set = general. Unknown preference never matches a target."""
    selected=selected_id(user)
    allowed=Q(target_institutions__isnull=True)
    if selected is not None:
        from .canonical_registry_r177 import equivalence
        allowed|=Q(target_institutions__pk__in=equivalence(selected))
    return qs.filter(allowed).distinct()


def cohort_report(actor,now=None):
    """Owner-only 30-day measured activity grouped by *current* self-selection."""
    from datetime import timedelta
    from django.utils import timezone
    from django.db.models import Count
    from accounts.models import StudentProfile
    from accounts.business_m09 import owner
    from accounts.campaigns_r64 import PREFIX
    from campus_gigs.models import JobApplication055k
    from .models import OpportunityApplication,CircleMembership,DomainEvent
    owner(actor);start=(now or timezone.now())-timedelta(days=30)
    reports={}
    field='user__student_profile__selected_university_id'
    for key,qs in [('opportunity_tracking',OpportunityApplication.objects.filter(updated_at__gte=start)),('gig_tracking',JobApplication055k.objects.filter(updated_at__gte=start)),('new_circle_memberships',CircleMembership.objects.filter(created_at__gte=start))]:
        reports[key]=list(qs.filter(**{field+'__isnull':False}).values(field).annotate(accounts=Count('user_id',distinct=True),actions=Count('pk')).filter(accounts__gte=5).order_by(field)[:1000])
        reports[key]=[{'institution':r[field],'accounts':r['accounts'],'actions':r['actions']} for r in reports[key]]
    raw=list(DomainEvent.objects.filter(kind=PREFIX+'entrant',created_at__gte=start).order_by('-pk').values_list('payload__entrant',flat=True)[:10001])
    reports['competition_participation']=None
    if len(raw)<=10000:
        # Only actual enrollments; no raw identities leave the report.
        from collections import Counter,defaultdict
        keys=set(raw);profiles=StudentProfile.objects.filter(user_id__in=keys,selected_university__isnull=False).values_list('user_id','selected_university_id')
        counts=Counter(raw);totals=defaultdict(lambda:[0,0])
        for uid,inst in profiles:
            totals[inst][0]+=1;totals[inst][1]+=counts[str(uid)]
        reports['competition_participation']=[{'institution':i,'accounts':n,'actions':a} for i,(n,a) in sorted(totals.items()) if n>=5]
    return reports
