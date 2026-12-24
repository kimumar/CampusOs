"""Server-authoritative, compact M25B quotas. No transcript or device counter storage."""
from datetime import timedelta
import hashlib
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from accounts.models import AIQuotaBucketM25B, AcademicUsageM24, StudentUser
from .ai_quota_rules_m25b import (
    CORE_DAILY_FREE, CORE_DAILY_PLUS, CORE_STORAGE_MAX, FREE_PROMO_DAILY, FREE_PROMO_MONTHLY,
    PLUS_GENERATION_DAILY, PLUS_GENERATION_MONTHLY, require_request_id,
    next_reset_seconds, request_hash, windows,
)

CORE_LEGACY_FEATURE = 'campus_ai_core_r161'


class CoreQuotaExceeded(ValueError):
    pass


class GenerationQuotaExceeded(ValueError):
    def __init__(self, retry, message='Generative AI allowance exhausted.'):
        super().__init__(message)
        self.retry = max(1, int(retry))


class QuotaReplay(ValueError):
    def __init__(self, message='This request was already reserved and will not be charged twice.', code='ai_request_replayed'):
        super().__init__(message)
        self.code = code


class QuotaStateError(ValueError):
    pass


def free_promo_runtime_enabled():
    """R286-OWNER1 superseded all Free generation and residual authorization.

    Legacy env/owner flags and historical quota receipts remain readable, but
    cannot authorize any new generation or reuse for ordinary Free accounts.
    """
    return False


def free_promo_capacity_ready(*, require_remaining=True):
    """Preview residual capacity; an already reserved request skips only the remaining-budget test."""
    if not free_promo_runtime_enabled():
        return False
    try:
        from .model_policy_r99 import configured_policy
        from .inference_budget_r158 import capacity, residual_status, RESERVE_SECONDS
        from .ai_quota_rules_m25b import lane_allocation
        from .career_ai_r139 import _quiet
        policy = configured_policy()
        if policy is None:
            return False
        measured, _ = capacity(policy)
        if lane_allocation(measured, 'free_promo') < RESERVE_SECONDS or (require_remaining and residual_status(measured)['residual_remaining_seconds'] < RESERVE_SECONDS):
            return False
        _quiet()
        return True
    except (ValueError, OSError, RuntimeError, TypeError, KeyError):
        return False


def _now(now=None):
    value = now or timezone.now()
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Server quota clock must be timezone-aware.')
    return value


def _locked_user(user_or_id):
    user_id = getattr(user_or_id, 'pk', user_or_id)
    if user_id is None:
        raise PermissionError('Campus AI account unavailable.')
    try:
        return StudentUser.objects.select_for_update().get(pk=user_id, is_active=True, email_verified=True, is_staff=False, is_superuser=False)
    except StudentUser.DoesNotExist as exc:
        raise PermissionError('Campus AI account unavailable.') from exc


def _validate_bucket(row, limit, *, strict_hash_count=False):
    if row is None:
        return
    hashes = row.request_hashes
    if not isinstance(hashes, list) or len(hashes) > limit or any(
        not isinstance(item, str) or len(item) != 64 or any(c not in '0123456789abcdef' for c in item)
        for item in hashes
    ):
        raise QuotaStateError('Quota idempotency state requires review.')
    if type(row.used) is not int or row.used < 0 or row.used > limit or row.used < len(hashes):
        raise QuotaStateError('Quota counter state requires review.')
    if strict_hash_count and row.used != len(hashes):
        raise QuotaStateError('Generation quota receipts do not match the counter.')


def _bucket(user, kind, window_start, *, limit):
    row, _ = AIQuotaBucketM25B.objects.select_for_update().get_or_create(
        user=user, kind=kind, window_start=window_start,
        defaults={'used': 0, 'request_hashes': []},
    )
    _validate_bucket(row, limit)
    return row


def _ordinary_free(user, now):
    from cwic.access056 import decisions
    state = decisions(user, now)
    if state['paid_access'] or state['state'] in {'trial', 'complimentary', 'sponsored', 'lifetime', 'paid'}:
        return False
    # Courtesy, sponsored, trial and previous paid periods cannot be used as a
    # proxy for an ordinary Free promotional grant while still active.
    from .subscription_rules055i import aware_datetime, current_expiry
    for field in ('trial_expires_at', 'complimentary_until', 'ambassador_until',
                  'sponsored_until', 'paid_until', 'google_paid_until'):
        expiry = getattr(user, field, None)
        if expiry is not None and (aware_datetime(expiry) is None or current_expiry(expiry,now)):
            return False
    if getattr(user, 'complimentary_lifetime', False):
        return False
    return state['features'].get('academics', False)


def _generation_tier(user, lane, now):
    from cwic.access056 import decisions
    state = decisions(user, now)
    if lane == 'paid_academic':
        from .generation_entitlement_r99 import eligible
        if not state['paid_access'] or not eligible(user, now):
            raise PermissionError('Verified paid, funded-sponsored or valid lifetime Plus is required.')
        return 'plus'
    if lane == 'free_promo':
        raise PermissionError('Free Campus AI is Logical-only.')
    raise ValueError('Invalid student inference lane.')


def _prune_user_buckets(user, day, month):
    # Lazy, bounded cleanup: no scheduled worker and no raw student content.
    AIQuotaBucketM25B.objects.filter(user=user, kind__in=('core_daily', 'generation_daily'),
                                     window_start__lt=day - timedelta(days=2)).delete()
    AIQuotaBucketM25B.objects.filter(user=user, kind='generation_monthly',
                                     window_start__lt=month - timedelta(days=35)).delete()
    # R163's rollback counter is needed only for the current/recent daily window.
    # Prune this M25B compatibility mirror with the same short retention; it is
    # not a transcript or a permanent usage ledger.
    AcademicUsageM24.objects.filter(user=user, feature=CORE_LEGACY_FEATURE,
                                    window_start__lt=day - timedelta(days=2)).delete()


def _legacy_core_operation(day):
    return hashlib.sha256(('campus-ai-core:' + str(day)).encode()).hexdigest()


def _legacy_core_used(user, day):
    # R163 used one canonical account/day operation. Unexpected additional
    # operations are ambiguous, not additive: mirroring their sum would count
    # them again on every request. Preserve them for review rather than erase
    # or invent a charge/credit.
    rows = list(AcademicUsageM24.objects.filter(
        user=user, feature=CORE_LEGACY_FEATURE, window_start=day
    ).values_list('operation', 'amount')[:2])
    if not rows:
        return 0
    if len(rows) != 1 or rows[0][0] != _legacy_core_operation(day):
        raise QuotaStateError('Legacy daily AI usage requires review.')
    used = rows[0][1]
    if type(used) is not int or not 0 <= used <= CORE_STORAGE_MAX:
        raise QuotaStateError('Legacy daily AI usage exceeds the maximum tier allowance.')
    return used


def _mirror_legacy_core(user, day, used):
    """Mirror the authoritative daily count into R163's legacy rollback counter."""
    row, _ = AcademicUsageM24.objects.select_for_update().get_or_create(
        user=user, feature=CORE_LEGACY_FEATURE, window_start=day, operation=_legacy_core_operation(day),
        defaults={'amount': used},
    )
    if row.amount < used:
        row.amount = used
        row.save(update_fields=['amount'])


def _guard_core_window(user, day):
    # Never treat clock rollback or future-dated stored usage as a fresh day.
    if (AIQuotaBucketM25B.objects.filter(user=user, kind='core_daily', window_start__gt=day).exists()
            or AcademicUsageM24.objects.filter(user=user, feature=CORE_LEGACY_FEATURE, window_start__gt=day).exists()):
        raise QuotaStateError('Daily AI quota clock or stored window requires review.')


def _validate_core_bucket(row):
    _validate_bucket(row, CORE_STORAGE_MAX)
    if row is not None and len(set(row.request_hashes)) != len(row.request_hashes):
        raise QuotaStateError('Daily AI request receipts require review.')


def core_status(user, now=None):
    # Use the same account lock as writers, so the tier, day and both counters
    # cannot be read from different committed account states.
    with transaction.atomic():
        locked = _locked_user(user)
        now = _now(now)
        from cwic.access056 import decisions
        state = decisions(locked, now)
        from .capacity_m27b import current
        limit = current()[1]['core_plus' if state['paid_access'] else 'core_free']
        period = windows(now)
        _guard_core_window(locked, period['day'])
        row = AIQuotaBucketM25B.objects.filter(user=locked, kind='core_daily', window_start=period['day']).first()
        _validate_core_bucket(row)
        legacy = _legacy_core_used(locked, period['day'])
        used = max(row.used if row else 0, legacy)
        return {'remaining': max(0, limit - used), 'limit': limit,
                'used': used, 'reset_date': str(period['next_day'])}


def reserve_core_locked(locked, request_id, now, payload=None):
    """Reserve the core-message allowance inside a caller-owned transaction/user lock."""
    request_id = require_request_id(request_id)
    now = _now(now)
    from cwic.access056 import decisions
    state = decisions(locked, now)
    from .capacity_m27b import current
    limit = current()[1]['core_plus' if state['paid_access'] else 'core_free']
    period = windows(now)
    _guard_core_window(locked, period['day'])
    _prune_user_buckets(locked, period['day'], period['month'])
    row = _bucket(locked, 'core_daily', period['day'], limit=CORE_STORAGE_MAX)
    _validate_core_bucket(row)
    legacy = _legacy_core_used(locked, period['day'])
    effective = max(row.used, legacy)
    if row.used != effective:
        row.used = effective
        row.save(update_fields=['used', 'updated_at'])
    digest = request_hash(settings.SECRET_KEY, str(locked.pk), 'core', request_id, payload)
    if digest in row.request_hashes:
        raise QuotaReplay('This Campus AI request was already reserved. It will not be charged twice; change the request to submit a new one.', 'core_request_replayed')
    # Retain the immediately preceding two daily buckets for replay detection.
    # A delayed network retry after Lagos midnight must not consume a second day.
    previous = AIQuotaBucketM25B.objects.filter(
        user=locked, kind='core_daily', window_start__gte=period['day']-timedelta(days=2),
        window_start__lt=period['day'],
    )
    for prior in previous:
        _validate_core_bucket(prior)
        if digest in prior.request_hashes:
            raise QuotaReplay('This Campus AI request was already reserved. It will not be charged twice; change the request to submit a new one.', 'core_request_replayed')
    if row.used >= limit:
        _mirror_legacy_core(locked, period['day'], row.used)
        raise CoreQuotaExceeded('Daily Campus AI message allowance exhausted. Saved chats remain readable.')
    row.request_hashes = [*row.request_hashes, digest]
    row.used += 1
    row.save(update_fields=['used', 'request_hashes', 'updated_at'])
    _mirror_legacy_core(locked, period['day'], row.used)
    return {'remaining': max(0, limit - row.used), 'limit': limit,
            'used': row.used, 'reset_date': str(period['next_day'])}


def reserve_core(user, request_id=None, now=None, payload=None):
    request_id = require_request_id(request_id)
    with transaction.atomic(durable=True):
        locked = _locked_user(user)
        # Sample server time after lock acquisition (including midnight waits).
        return reserve_core_locked(locked, request_id, _now(now), payload)


def _generation_receipts(user, period):
    """Reconcile the bounded retained receipts under the account lock.

    Daily receipts are kept for the current and preceding two days; monthly
    receipts for the current and preceding calendar month. Never invent credits
    or silently discard inconsistent counters. A monthly receipt may legitimately
    outlive its daily receipt after bounded pruning.
    """
    day, month = period['day'], period['month']
    previous = (month - timedelta(days=1)).replace(day=1)
    daily_query = AIQuotaBucketM25B.objects.filter(user=user, kind='generation_daily')
    monthly_query = AIQuotaBucketM25B.objects.filter(user=user, kind='generation_monthly')
    cutoff = day - timedelta(days=2)
    # Fetch one extra row to detect out-of-window or malformed stored state,
    # rather than issuing separate existence queries on every status read.
    daily_rows = list(daily_query.filter(window_start__gte=cutoff)[:4])
    monthly_rows = list(monthly_query.filter(window_start__gte=previous)[:3])
    if (len(daily_rows) > 3 or len(monthly_rows) > 2 or
            any(row.window_start > day for row in daily_rows) or
            any(row.window_start > month for row in monthly_rows)):
        raise QuotaStateError('Generation quota clock or stored window requires review.')
    months, days = {}, {}
    monthly_seen = set()
    for row in monthly_rows:
        _validate_bucket(row, PLUS_GENERATION_MONTHLY, strict_hash_count=True)
        receipts = set(row.request_hashes)
        if (row.window_start not in (previous, month) or row.window_start in months or
                len(receipts) != row.used or monthly_seen.intersection(receipts)):
            raise QuotaStateError('Monthly generation receipts require review.')
        months[row.window_start] = row
        monthly_seen.update(receipts)
    daily_seen = set()
    matched = {}
    for row in daily_rows:
        _validate_bucket(row, PLUS_GENERATION_DAILY, strict_hash_count=True)
        receipts = set(row.request_hashes)
        month_key = row.window_start.replace(day=1)
        counterpart = months.get(month_key)
        if (row.window_start in days or len(receipts) != row.used or
                daily_seen.intersection(receipts) or
                (receipts and (counterpart is None or not receipts.issubset(counterpart.request_hashes)))):
            raise QuotaStateError('Daily generation receipts require review.')
        days[row.window_start] = row
        daily_seen.update(receipts)
        matched.setdefault(month_key, set()).update(receipts)
    # If the entire elapsed month is still inside daily retention, no monthly
    # receipt can legitimately lack a daily counterpart.
    for month_key, row in months.items():
        if month_key >= cutoff and set(row.request_hashes) != matched.get(month_key, set()):
            raise QuotaStateError('Monthly generation receipts lack retained daily counterparts.')
    return days.get(day), months.get(month), months.get(previous)


def generation_status(user, now=None):
    # Same account lock and time boundary as reservation; do not publish a
    # daily/monthly pair from different commits or an obsolete student tier.
    with transaction.atomic():
        current = _locked_user(user)
        now = _now(now)
        return _generation_status_locked(current, now)


def _generation_status_locked(current, now):
    period = windows(now)
    from .generation_entitlement_r99 import eligible
    from cwic.access056 import decisions
    state = decisions(current, now)
    from .capacity_m27b import current as capacity_policy
    limits=capacity_policy()[1]
    if state['paid_access'] and eligible(current, now):
        tier, enabled = 'plus', True
        daily_limit, monthly_limit = limits['plus_daily'], limits['plus_monthly']
    elif _ordinary_free(current, now):
        tier, enabled = 'free', free_promo_capacity_ready()
        daily_limit = limits['promo_daily'] if enabled else 0
        monthly_limit = limits['promo_monthly'] if enabled else 0
    else:
        tier, enabled, daily_limit, monthly_limit = 'ineligible', False, 0, 0
    daily, monthly, _ = _generation_receipts(current, period)
    daily_used = daily.used if daily else 0
    monthly_used = monthly.used if monthly else 0
    return {
        'tier': tier, 'enabled': enabled,
        'daily_limit': daily_limit, 'daily_used': daily_used,
        'daily_remaining': max(0, daily_limit - daily_used),
        'daily_reset_date': str(period['next_day']),
        'monthly_limit': monthly_limit, 'monthly_used': monthly_used,
        'monthly_remaining': max(0, monthly_limit - monthly_used),
        'monthly_reset_date': str(period['next_month']),
        'free_promo_runtime_enabled': free_promo_runtime_enabled(),
    }


def reserve_generation_locked(user, lane, request_id, now=None, payload=None):
    """Reserve daily+monthly account quotas while caller holds the user row lock."""
    now = _now(now)
    request_id = require_request_id(request_id)
    tier = _generation_tier(user, lane, now)
    from .capacity_m27b import current
    limits=current()[1]
    daily_limit,monthly_limit=(limits['plus_daily'],limits['plus_monthly']) if tier=='plus' else (limits['promo_daily'],limits['promo_monthly'])
    period = windows(now)
    daily, monthly, previous_month = _generation_receipts(user, period)
    digest = request_hash(settings.SECRET_KEY, str(user.pk), 'generation', request_id, payload)
    if any(row is not None and digest in row.request_hashes for row in (monthly, previous_month)):
        raise QuotaReplay('This generation request was already reserved. It will not be charged twice.', 'generation_request_replayed')
    # Reconcile before pruning or writing. Every mutation remains inside the
    # existing durable student inference transaction; any rejected admission
    # reverses all legs. Committed attempts remain charged, including failure.
    if (daily.used if daily else 0) >= daily_limit:
        raise GenerationQuotaExceeded(next_reset_seconds(now, period['next_day']), 'Daily generative AI allowance exhausted.')
    if (monthly.used if monthly else 0) >= monthly_limit:
        raise GenerationQuotaExceeded(next_reset_seconds(now, period['next_month']), 'Monthly generative AI allowance exhausted.')
    _prune_user_buckets(user, period['day'], period['month'])
    daily = daily if daily is not None else _bucket(user, 'generation_daily', period['day'], limit=PLUS_GENERATION_DAILY)
    monthly = monthly if monthly is not None else _bucket(user, 'generation_monthly', period['month'], limit=PLUS_GENERATION_MONTHLY)
    daily.request_hashes = [*daily.request_hashes, digest]
    daily.used += 1
    monthly.request_hashes = [*monthly.request_hashes, digest]
    monthly.used += 1
    daily.save(update_fields=['used', 'request_hashes', 'updated_at'])
    monthly.save(update_fields=['used', 'request_hashes', 'updated_at'])
    return {'tier': tier, 'daily_remaining': daily_limit - daily.used,
            'monthly_remaining': monthly_limit - monthly.used,
            'daily_reset_date': str(period['next_day']),
            'monthly_reset_date': str(period['next_month'])}


def private_deletion_revision(account):
    """Bind receipts to the existing confirmed deletion-only snapshot, not its content."""
    from accounts.models import AcademicRecord
    rows=list(AcademicRecord.objects.filter(user_id=account,kind='brain_state',record_id='private_deletion_r273').values_list('server_revision','is_deleted','sync_managed')[:2])
    if not rows:return 0
    if len(rows)!=1 or type(rows[0][0]) is not int or rows[0][0]<1 or rows[0][1] or not rows[0][2]:raise ValueError('Private deletion history requires review')
    return rows[0][0]


def reuse_core(account, lane, request_id, payload, *, origin, policy, token, check, context=None, witness=None, privacy_revision=None):
    """Authorize a completed device-held draft using existing quota receipts.

    New turns consume core allowance, not generation or compute. Replaying the
    last signed request can return the same draft without a second core charge.
    Invalid/expired tokens cannot fall through to fresh generation.
    """
    from .reuse_rules_m35b import binding, verify, renew
    from .capacity_m27b import current, sampled_logical_metric
    request_id=require_request_id(request_id)
    with transaction.atomic(durable=True):
        user=_locked_user(account)
        now=_now()
        check()
        _generation_tier(user,lane,now)
        revision=current()[0]
        deletion_revision=private_deletion_revision(account)
        if privacy_revision is not None and deletion_revision!=privacy_revision:raise QuotaReplay('Private academic data changed.','study_reuse_expired')
        try:
            bound=binding(str(user.pk),str(user.browser_security_epoch),origin,lane,policy,payload,revision,context=context,witness=witness,privacy_revision=deletion_revision)
            verified=verify(settings.SECRET_KEY,bound,token,int(now.timestamp()))
        except ValueError as exc:
            raise QuotaReplay('This saved study response is no longer current. Submit again if you want a fresh response.','study_reuse_expired') from exc
        _,original,last,_=verified
        period=windows(now)
        _,month,previous=_generation_receipts(user,period)
        generation_digest=request_hash(settings.SECRET_KEY,str(user.pk),'generation',original)
        if not any(r is not None and generation_digest in r.request_hashes for r in (month,previous)):
            raise QuotaStateError('Original study allowance receipt unavailable.')
        if request_id==last:
            _guard_core_window(user,period['day'])
            digest=request_hash(settings.SECRET_KEY,str(user.pk),'core',request_id)
            rows=list(AIQuotaBucketM25B.objects.filter(user=user,kind='core_daily',window_start__gte=period['day']-timedelta(days=2),window_start__lte=period['day'])[:4])
            if len(rows)>3:raise QuotaStateError('Study request receipt state requires review.')
            for row in rows:_validate_core_bucket(row)
            if sum(digest in row.request_hashes for row in rows)!=1:
                raise QuotaStateError('Study request receipt unavailable.')
        else:
            reserve_core_locked(user,request_id,now,payload)
        check()
        if current()[0]!=revision or private_deletion_revision(account)!=deletion_revision:raise QuotaStateError('Capacity or private data changed.')
        renewed=renew(settings.SECRET_KEY,bound,verified,request_id)
    if request_id!=last:sampled_logical_metric(lane,'verified_reuse',request_id)
    return renewed


def issue_reuse_receipt(account, lane, request_id, payload, *, origin, policy, result, check, context=None, witness=None, privacy_revision=None):
    """No stored answer or additional quota; issue only after full publication fences."""
    from .reuse_rules_m35b import binding, issue, eligible_result, eligible_request
    if lane!='paid_academic' or not eligible_request(payload,context,witness) or not eligible_result(result,payload.get('question'),data=payload):return None
    # No database writes; current account/epoch and generation access must match.
    user=StudentUser.objects.filter(pk=account,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if user is None:raise PermissionError('Academic access changed.')
    check();now=_now();_generation_tier(user,lane,now)
    from .capacity_m27b import current
    deletion_revision=private_deletion_revision(account)
    if privacy_revision is not None and deletion_revision!=privacy_revision:return None
    token=issue(settings.SECRET_KEY,binding(str(user.pk),str(user.browser_security_epoch),origin,lane,policy,payload,current()[0],context=context,witness=witness,privacy_revision=deletion_revision),request_id,result,int(now.timestamp()),data=payload)
    check()
    return token if private_deletion_revision(account)==deletion_revision else None
