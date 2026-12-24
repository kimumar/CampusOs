from django.db.models import Q, Case, When, Value, IntegerField, Exists, OuterRef, F, Count, Prefetch
from django.utils import timezone
from .models import MaintenanceRun
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import JobOpportunity, StudentJobPreference, CareerCategory
from .models036 import SavedJob036
from .policy import HasGigsPremium, STATES, eligible_jobs, premium_eligible
from .department_matching import career_slugs, matching_context, ranked_candidates, advisory_match, MAX_MATCH_CANDIDATES, MATCH_NOTICE


def serialize(job):
    from .licensed040 import PROVIDER,CREDIT
    # The installed 038b client displays employer in every job card. This compatibility
    # label ensures licence attribution appears even before a future mobile UI update.
    from .aggregators043a import PROVIDERS
    partner = PROVIDERS.get(job.source.access_method)
    credit = ('via '+partner['name']) if partner else CREDIT if job.source.access_method==PROVIDER else ''
    verification = getattr(job, "verification036", None)
    evidence = verification.evidence if verification and isinstance(verification.evidence, dict) else {}
    assessment = evidence.get("assessment047")
    dimensions = assessment.get("dimensions", {}) if isinstance(assessment, dict) else {}
    experience_status = dimensions.get("beginner") if isinstance(dimensions, dict) else None
    if experience_status not in ("supported", "experience_not_stated"):
        experience_status = "unconfirmed"
    employer = job.employer + (' • ' + credit if credit else '')
    return {
        "id": job.pk, "title": job.title, "employer": employer,
        "engine_verified": bool(evidence.get("http_verified") is True and not partner),
        "description": job.description, "arrangement": job.arrangement,
        "skill_evidence": evidence.get("skills046d", []) if isinstance(evidence.get("skills046d"), list) else [],
        "arrangement_label": {"remote":"Remote", "onsite":"On-site", "hybrid":"Hybrid"}.get(job.arrangement,"Unconfirmed"),
        "payment_status": "paid" if job.paid_confirmed else ("unpaid" if job.compensation == "Unpaid" else "unconfirmed"),
        "payment_disclaimer": "Compensation is not confirmed by the employer. Verify before applying." if not job.paid_confirmed and job.compensation != "Unpaid" else ("Unpaid — experience only. No financial compensation." if job.compensation == "Unpaid" else ""),
        "experience_status": experience_status,
        "student_work_evidence": assessment.get("student_work_r242", {}) if isinstance(assessment, dict) else {},
        "provider_status_verified": bool(partner and evidence.get("http_verified") is True and evidence.get("verification_method") == "provider_status_api"),
        "experience_notice": ("Experience not specified in published requirements; confirm suitability with the employer." if experience_status == "experience_not_stated" else "Read the employer's latest requirements before applying. Campus Gigs excludes roles requiring more than two years of experience."),
        "nigeria_eligibility_status": job.nigeria_eligibility_status,
        "location_notice": (
            "Nigeria eligibility is not explicitly confirmed. The listing does not state a known exclusion; check requirements before applying."
            if job.nigeria_eligibility_status in ("potential", "unknown")
            else ("Check the employer’s current location requirements before applying." if job.arrangement != "remote" else "Nigeria eligibility supported by reviewed listing evidence. Confirm current requirements before applying.")
        ),

        "state": job.state, "city": job.city, "compensation": job.compensation,
        "application_url": job.application_url, "source": credit or ("Verified employer submission" if job.source.access_method=="employer_submission_r74" else job.source.name), "verification_method": "provider_status_api" if partner else "application_page",
        "deadline": job.deadline.isoformat() if job.deadline else None,
        "last_verified": job.last_verified.isoformat() if job.last_verified else None,
        "categories": [category.name for category in job.categories.all()],
        "category_slugs": [category.slug for category in job.categories.all()],
        "recommendation_reasons": recommendation_reasons(job),
    }


def catalogue_counts(qs,providers):
    # Count distinct listings, not joined category rows. All counters use the
    # same database snapshot and the same eligible/search-filtered queryset.
    verified=Q(verification036__evidence__http_verified=True)
    partner=Q(source__access_method__in=list(providers))
    counts=qs.order_by().aggregate(total=Count("pk",distinct=True),
        verified=Count("pk",filter=verified & ~partner,distinct=True),
        provider=Count("pk",filter=verified & partner,distinct=True))
    return counts["total"],counts["verified"],counts["provider"]

def recommendation_reasons(job):
    reasons = []
    if getattr(job, "department_match", False):
        reasons.append("Matches your department")
    if getattr(job, "confirmed_match", 0):
        reasons.append("Nigeria eligibility confirmed")
    if getattr(job, "local_match", 0):
        reasons.append("In your selected state")
    return reasons


def rank_recommendations(qs, user, state):
    # 'general' is deliberately not a personalized academic match.
    profile = getattr(user, "student_profile", None)
    slugs = career_slugs(profile.department if profile else "") - {"general"}
    matches = JobOpportunity.categories.through.objects.filter(
        jobopportunity_id=OuterRef("pk"), careercategory__slug__in=sorted(slugs))
    confirmed = Q(nigeria_eligibility_status="confirmed")
    local = Q(arrangement__in=["onsite", "hybrid"], state=state) if state in STATES else Q(pk__isnull=True)
    return qs.annotate(
        department_match=Exists(matches),
        confirmed_match=Case(When(confirmed, then=Value(1)), default=Value(0), output_field=IntegerField()),
        local_match=Case(When(local, then=Value(1)), default=Value(0), output_field=IntegerField()),
    ).order_by("-department_match", "-confirmed_match", "-local_match", "-paid_confirmed", F("last_verified").desc(nulls_last=True), "-pk")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def access(request):
    preference = StudentJobPreference.objects.filter(user=request.user).first()
    from accounts.recruitment_delivery_r74 import enabled
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,"account",rights=True) is None:return Response(status=403)
    response=Response({"recruitment_enabled": enabled(), "allowed": premium_eligible(request.user), "residence_state": preference.residence_state if preference else "", "states": STATES})
    response["Cache-Control"]="private, no-store";return response


@api_view(["GET", "PATCH"])
@permission_classes([HasGigsPremium])
def preference(request):
    if not premium_eligible(request.user):return Response(status=403)
    if request.method == "GET":
        state=StudentJobPreference.objects.filter(user=request.user).values_list("residence_state",flat=True).first() or ""
        if not premium_eligible(request.user):return Response(status=403)
        response=Response({"residence_state":state,"states":STATES});response["Cache-Control"]="private, no-store";return response
    if request.method == "PATCH":
        state = str(request.data.get("residence_state", "")).strip()
        if state and state not in STATES:
            return Response({"detail": "Select a valid Nigerian state or FCT."}, status=400)
        obj, _ = StudentJobPreference.objects.get_or_create(user=request.user)
        if obj.residence_state != state:
            obj.residence_state = state
            obj.save(update_fields=["residence_state", "updated_at"])
    if not premium_eligible(request.user):return Response(status=403)
    response=Response({"residence_state": obj.residence_state, "states": STATES});response["Cache-Control"]="private, no-store";return response


@api_view(["GET"])
@permission_classes([HasGigsPremium])
def jobs(request):
    return catalogue(request)


def catalogue(request, *, assistant_limit=None):
    """Shared read implementation with fresh entitlement before and after projection."""
    if not premium_eligible(request.user):return Response({"detail":"Current Plus access required."},status=403)
    if assistant_limit is not None and (type(assistant_limit) is not int or not 1<=assistant_limit<=10 or request.query_params.get('section')!='recommended'):
        return Response({'detail':'Invalid assistant scope'},status=400)
    state = StudentJobPreference.objects.filter(user=request.user).values_list("residence_state",flat=True).first() or ""
    section = request.query_params.get("section", "general")
    if section not in {"general", "department", "state", "explore", "saved", "recommended", "experience", "promoted"}:
        return Response({"detail": "Invalid section."}, status=400)
    qs = eligible_jobs(state,include_experience=section in ('experience','saved'),user=request.user)
    if section == 'experience':
        qs=qs.filter(paid_confirmed=False,compensation='Unpaid',arrangement='remote')
    if section == "saved":
        qs = qs.filter(savedjob036__user=request.user)
    arrangement = request.query_params.get("arrangement", "")
    if arrangement in ("remote", "onsite", "hybrid"):
        qs = qs.filter(arrangement=arrangement)
    category = request.query_params.get("category", "").strip()[:100]
    if category:
        qs = qs.filter(categories__slug=category)
    department = request.query_params.get("department", "").strip()[:160]
    if section == "explore" and department:
        qs = qs.filter(categories__slug__in=career_slugs(department))
    if section == "state":
        qs = qs.filter(arrangement__in=["onsite", "hybrid"], state=state) if state else qs.none()
    if section == "department":
        profile = getattr(request.user, "student_profile", None)
        dept = profile.department.strip() if profile else ""
        if dept:
            # Only matching category tags; never widen employer eligibility filters.
            qs = qs.filter(categories__slug__in=career_slugs(dept))
        else:
            qs = qs.none()
    try:
        offset = int(request.query_params.get("offset", "0"))
    except (TypeError, ValueError):
        return Response({"detail": "Invalid offset."}, status=400)
    if offset < 0 or offset > 100000:
        return Response({"detail": "Offset out of range."}, status=400)
    raw_query = request.query_params.get("q", "").strip()
    try: context=matching_context(raw_query) if section=="recommended" else matching_context('')
    except ValueError as exc:return Response({"detail":str(exc)},status=400)
    query=context['text'] if section=="recommended" else raw_query[:120]
    if section=="recommended" and context['mode']:qs=qs.filter(arrangement=context['mode'])
    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(employer__icontains=query) | Q(categories__name__icontains=query))
    eligibility = request.query_params.get("eligibility", "")
    if eligibility == "confirmed":
        qs = qs.filter(Q(nigeria_eligibility_status="confirmed"))
    elif eligibility == "potential":
        qs = qs.filter(nigeria_eligibility_status__in=("potential", "unknown"))
    if request.query_params.get("pay") == "paid" or (section=="recommended" and context['paid']):
        qs = qs.filter(paid_confirmed=True)
    ordered = qs.distinct().select_related("source", "verification036").prefetch_related("categories")
    if section == "recommended":
        ordered = rank_recommendations(ordered, request.user, state)
    else:
        ordered = ordered.order_by("-last_verified", "-pk")
    if section=='promoted':
        from accounts.recruitment_delivery_r74 import serve
        item=serve(request.user,ordered) if offset==0 else None
        results=[] if not item else [{**serialize(item[0]),'sponsored_recruitment':True,'promotion_token':item[1]}]
        if not premium_eligible(request.user):return Response({"detail":"Current Plus access required."},status=403)
        response=Response({'results':results,'total':len(results),'verified_total':len(results),'next_offset':None,'residence_state':state,'refresh_notice':'Optional sponsored recruitment. Verification is independent of payment.'})
        response['Cache-Control']='private, no-store'
        return response
    from .aggregators043a import PROVIDERS
    if assistant_limit is None:total,verified_total,partner_verified_total = catalogue_counts(qs,PROVIDERS)
    # Do not fetch large source evidence blobs or unused source metadata.
    ordered=ordered.defer('source_evidence','source__last_error').prefetch_related(None).prefetch_related(
        Prefetch('categories',queryset=CareerCategory.objects.only('pk','name','slug')))
    if section=="recommended":
        # Authoritative catalogue filters run before the bounded, advisory ranking.
        candidates=[serialize(job) for job in ordered[:MAX_MATCH_CANDIDATES]]
        profile=getattr(request.user,'student_profile',None)
        from cwic.views import member
        ranked=ranked_candidates(candidates,context,department=profile.department if profile else '',state=state,verified_enrollment=member(request.user) is not None)
        if assistant_limit is not None:
            if not premium_eligible(request.user):return Response(status=403)
            response=Response({'results':ranked[:assistant_limit],'refresh_notice':MATCH_NOTICE});response['Cache-Control']='private, no-store';return response
        results=ranked[offset:offset+50]; next_offset=offset+len(results) if offset+len(results)<len(ranked) else None
    else:
        results=[serialize(job) for job in ordered[offset:offset+50]];next_offset=offset+len(results) if offset+len(results)<total else None
    last_run = MaintenanceRun.objects.filter(task__in=["jobs_weekly_refresh", "jobs_publish", "gigs035", "gigs036"], status__in=["success", "partial"]).order_by("-finished_at").first()
    payload={"results": results, "total": total, "verified_total": verified_total, "provider_verified_total": partner_verified_total, "next_offset": next_offset, "residence_state": state,
        "last_refresh": last_run.finished_at.isoformat() if last_run and last_run.finished_at else None,
        "refresh_notice": MATCH_NOTICE if section=="recommended" else "Approved sources are refreshed on scheduled runs, subject to employer availability."}
    if not premium_eligible(request.user):return Response({"detail":"Current Plus access required."},status=403)
    response=Response(payload);response["Cache-Control"]="private, no-store"
    return response


@api_view(["GET"])
@permission_classes([HasGigsPremium])
def detail(request, pk):
    return catalogue_detail(request, pk)


def catalogue_detail(request, pk):
    if not premium_eligible(request.user):return Response({"detail":"Current Plus access required."},status=403)
    state = StudentJobPreference.objects.filter(user=request.user).values_list("residence_state", flat=True).first() or ""
    job = get_object_or_404(eligible_jobs(state,include_experience=True,user=request.user), pk=pk)
    payload=serialize(job)
    profile=getattr(request.user,'student_profile',None)
    from cwic.views import member
    guidance=advisory_match(payload,matching_context(''),department=profile.department if profile else '',state=state,verified_enrollment=member(request.user) is not None)
    guidance.pop('score');payload.update(guidance)
    if not premium_eligible(request.user):return Response({"detail":"Current Plus access required."},status=403)
    response = Response(payload)
    response["Cache-Control"] = "private, no-store"
    return response


@api_view(["POST"])
@permission_classes([HasGigsPremium])
def promotion_click(request, pk):
    state = StudentJobPreference.objects.filter(user=request.user).values_list("residence_state", flat=True).first() or ""
    job = get_object_or_404(eligible_jobs(state,user=request.user), pk=pk)
    from accounts.recruitment_delivery_r74 import click
    try:click(request.user,job,request.data.get('token'))
    except (ValueError,PermissionError):return Response({'detail':'Promotion no longer available.'},status=400)
    payload=serialize(job)
    if not premium_eligible(request.user):return Response(status=403)
    response=Response(payload);response["Cache-Control"]="private, no-store";return response


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def report_job(request, pk):
    from .models import JobReport055j
    state = StudentJobPreference.objects.filter(user=request.user).values_list('residence_state',flat=True).first() or ''
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,'account',rights=True) is None:return Response(status=403)
    from .models036 import SavedJob036
    from .models import JobApplication055k, JobOpportunity
    # Reporting an already known listing is a safety action; never disclose listing data.
    if (SavedJob036.objects.filter(user=request.user,job_id=pk).exists() or
        JobApplication055k.objects.filter(user=request.user,job_id=pk).exists()):
        job=get_object_or_404(JobOpportunity,pk=pk)
    else:
        if not premium_eligible(request.user):return Response(status=404)
        job=get_object_or_404(eligible_jobs(state,include_experience=True,user=request.user),pk=pk)
    JobReport055j.objects.get_or_create(job=job,reporter=request.user)
    return Response({'detail':'Thank you. This listing has been flagged for owner review.'})
