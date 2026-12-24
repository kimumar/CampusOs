"""Owner-controlled listing lifecycle over existing campaign and settlement services."""
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from uuid import uuid4
from . import campaigns_r64 as svc
from . import listing_rules_r163 as rules
from .business_m09 import owner

RATE_ID='ad-event'

def current_rate():
    row=svc.latest('listing_rate',RATE_ID)
    return (row.pk,rules.rate(row.payload['amount_kobo'],row.payload['days'])) if row else (0,dict(rules.DEFAULT_RATE))

@transaction.atomic
def publish_rate(actor,expected,amount,days,reason):
    owner(actor);svc.lock();svc.require_revision(svc.latest('listing_rate',RATE_ID),expected)
    from .campaign_rules_r64 import text
    from .models import ListingCommissionPolicyM26A
    from .business_acquisition_m26a import current_listing_policy
    from django.db.models import Q
    proposed=rules.rate(amount,days)
    active=current_listing_policy()
    if (active and max(active.initial_kobo,active.renewal_kobo)>amount) or ListingCommissionPolicyM26A.objects.filter(effective_at__gt=timezone.now()).filter(Q(initial_kobo__gt=amount)|Q(renewal_kobo__gt=amount)).exists():raise ValueError('Review current and scheduled commission terms before reducing listing price')
    return svc.append('listing_rate',RATE_ID,{**proposed,'reason':text(reason,240)},actor)

def package_current(row):
    if not row or not row.payload.get('enabled'):return False
    if row.payload['kind'] not in rules.LISTING_KINDS:return True
    revision,rate=current_rate()
    return rules.quote_current(row.payload,rate,revision)

def _draft_access(actor,partner_id,identity,expected,*,as_owner):
    if as_owner:owner(actor)
    else:
        svc.student_account(actor)
        if str(actor.pk)!=partner_id:raise PermissionError('Own draft required')
    from .models import StudentUser
    if not StudentUser.objects.filter(pk=partner_id,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise PermissionError('Verified business required')
    business=svc.latest('partner',partner_id)
    if not business or business.payload['state']!='approved':raise PermissionError('Approved business required')
    old=svc.latest('listing_draft',identity);svc.require_revision(old,expected)
    if old and (old.payload['partner']!=partner_id or old.payload.get('submitted')):raise PermissionError('Draft unavailable')
    return old

def save_draft(actor,partner_id,identity,expected,raw,uploads,*,as_owner=False):
    from contextlib import nullcontext
    from .listing_media_r163 import processing_slot,normalize_upload,store_normalized,root
    identity=identity or uuid4().hex
    if len(identity)!=32 or any(c not in '0123456789abcdef' for c in identity):raise ValueError('Invalid draft identifier')
    old=_draft_access(actor,partner_id,identity,expected,as_owner=as_owner)
    media={k:old.payload['creative'][k] for k in rules.MEDIA_FIELDS if old and k in old.payload['creative'] and not raw.get('remove_'+k)}
    rules.creative(raw,media)
    if any(k not in rules.MEDIA_FIELDS for k in uploads):raise ValueError('Unsupported upload field')
    created=[]
    try:
        with processing_slot() if uploads else nullcontext():
            # Bounded decoding is outside the shared financial writer lock.
            prepared={k:normalize_upload(uploads[k],k) for k in rules.MEDIA_FIELDS if k in uploads}
            with transaction.atomic():
                svc.lock();_draft_access(actor,partner_id,identity,expected,as_owner=as_owner)
                for k,value in prepared.items():
                    media[k]=store_normalized(value,k);created.append(media[k])
                fields=rules.creative(raw,media)
                return svc.append('listing_draft',identity,{'partner':partner_id,'creative':fields,'submitted':False},actor)
    except Exception:
        for ref in created:(root()/ref['name']).unlink(missing_ok=True)
        raise

def draft_for_submit(actor,identity,expected):
    draft=svc.latest('listing_draft',identity);svc.require_revision(draft,expected)
    if not draft or draft.payload['partner']!=str(actor.pk) or draft.payload['submitted']:raise PermissionError('Current own draft required')
    validate_creative(draft.payload['creative']);return draft

def validate_creative(data):
    if not rules.meaningful(data):raise ValueError('Meaningful reviewed text or media required')
    from .listing_media_r163 import checked_file
    for k in rules.MEDIA_FIELDS:
        if k in data:checked_file(data[k])

@transaction.atomic
def publish_listing(actor,identity,expected,reason):
    owner(actor);svc.lock();row=svc.latest('campaign',identity);svc.require_revision(row,expected)
    if not row:raise ValueError('Unknown listing')
    data=dict(row.payload);now=timezone.now()
    from .university_ad_pricing_m27a import require_sellable
    require_sellable(data)
    start,expiry=rules.publication_window(data,now)
    if not svc.campus_partner_current(data):raise ValueError('Business approval changed')
    from .models import StudentUser
    if not StudentUser.objects.filter(pk=data['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Business account no longer verified')
    switch=svc.latest('switch',data['terms']['kind'])
    if not switch or not switch.payload['enabled'] or not svc.funding(data)[0]:raise ValueError('Reviewed settled funding and enabled category required')
    validate_creative(data['creative'])
    from .campaign_rules_r64 import text
    return svc.append('campaign',identity,{**data,'request_starts_at':data['starts_at'],'request_ends_at':data['ends_at'],'starts_at':start,'ends_at':expiry,'published_at':start,'publication_reason':text(reason,240)},actor)
