"""Authoritative, read-only sponsored Plus entitlement; no financial side effects."""


def funded_end(user, now, *, require_current_membership=True):
    """Shared funded-seat boundary. Projection is not access authorization."""
    from django.db.models import Max
    from .models import SponsoredSeatM05
    from cwic.models import AcademicMembership
    if not user or (require_current_membership and not (user.is_authenticated and user.is_active and user.email_verified)):
        return None
    from cwic.subscription_rules055i import current_expiry
    from cwic.subscription_rules055i import aware_datetime
    if aware_datetime(now) is None:
        return None
    seats = SponsoredSeatM05.objects.filter(
        user=user, revoked_at__isnull=True, allocated_at__lte=now,
        agreement__state='active', agreement__revoked_at__isnull=True,
        agreement__sponsor__active=True, agreement__starts_at__lte=now,
        agreement__ends_at__gt=now, agreement__movement__isnull=False,
        agreement__movement__kind__in=('sponsor_funding_m05','sponsor_installment_r14','campaign_batch_r67'),
        agreement__movement__statement__signed_kobo__gt=0,
    )
    if require_current_membership:
        campuses = AcademicMembership.objects.filter(user=user, verified=True).values('unit__university_id')
        seats = seats.filter(agreement__university_id__in=campuses)
    # Legacy route remains bound to its original unique movement. A shared
    # bank batch proves funding only through the specific sponsor allocation.
    legacy = seats.filter(agreement__grouped_funding=False,agreement__movement__kind__in=('sponsor_funding_m05','sponsor_installment_r14'))
    end = legacy.aggregate(end=Max('agreement__ends_at'))['end']
    from .opay_grouped_sponsor_r351 import collected
    from .sponsorship_rules_m05 import contract_total
    from django.core.exceptions import ObjectDoesNotExist
    for seat in seats.filter(agreement__grouped_funding=True,agreement__movement__kind='campaign_batch_r67').select_related('agreement')[:1001]:
        try:
            if collected(seat.agreement)==contract_total(seat.agreement.seat_count,seat.agreement.unit_kobo):
                end=max(end,seat.agreement.ends_at) if end else seat.agreement.ends_at
        except (ValueError,ObjectDoesNotExist,KeyError,TypeError):
            continue
    return end if current_expiry(end,now) else None

def current_end(user, now):
    from cwic.subscription_rules055i import current_expiry
    projected = getattr(user, 'sponsored_until', None)
    if not current_expiry(projected, now):
        return None
    end = funded_end(user, now)
    return min(projected,end) if current_expiry(end,now) else None
