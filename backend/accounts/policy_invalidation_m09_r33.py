"""Read-only policy change token and prospective execution guards.
No payment credentials, private account records, or provider requests in token.
A token is a freshness hint, never payment authorization.
"""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import salted_hmac
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.throttling import UserRateThrottle
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .policy_runtime_m09 import resolve, digest
from .business_rules_m09 import programme_values


def programme_snapshot(now):
    from .business_rules_m09 import PROGRAMME_KEYS
    from .financial_core_rules_m14 import legacy_pool_period
    from .models import RewardProgrammeActivationM14
    from django.db.models import OuterRef,Subquery
    # Exactly the same latest effective row per programme, including ties and
    # future-created records, but one query rather than one per programme.
    eligible=RewardProgrammeActivationM14.objects.filter(programme__in=PROGRAMME_KEYS,effective_at__lte=now,created_at__lte=now)
    latest=eligible.filter(programme=OuterRef('programme')).order_by('-effective_at','-pk').values('pk')[:1]
    programmes={name:None for name in sorted(PROGRAMME_KEYS)}
    for name,pk,policy_id,enabled in eligible.filter(pk=Subquery(latest)).order_by().values_list('programme','pk','policy_id','enabled'):
        programmes[name]=(pk,policy_id,enabled and (name not in ('campus','profit') or legacy_pool_period(now)))
    return programmes


def revision():
    from .models import (CampusBusinessSettings, ProviderPriceChangeM10,
        WithdrawalMinimumActivationM14, PersonalPolicyActivationM13)
    from django.conf import settings
    now=timezone.now()
    row,config=resolve(now)
    local=CampusBusinessSettings.objects.filter(pk=1).values('monthly_price_ngn',
        'monthly_intro_price_ngn','monthly_sales_enabled','trial_days','offline_hours').first()
    providers=list(ProviderPriceChangeM10.objects.filter(policy=row).order_by('provider','pk').values_list('pk','provider','state','requested_intro_kobo','requested_monthly_kobo','error_class')) if row else []
    if row is None:
        from .provider_prices_m10 import default_catalogue_status
        observed=default_catalogue_status()
        # Provider readback_sha256 is evidence, not a financial configuration change.
        providers={name:{k:item.get(k) for k in ('state','matches','monthly_kobo','intro_kobo','intro_active','error_class')}
            for name,item in observed.get('providers',{}).items()}
    minimum=WithdrawalMinimumActivationM14.objects.order_by('-pk').values_list('pk','policy_id','minimum_kobo').first()
    personal=PersonalPolicyActivationM13.objects.order_by('-pk').values_list('pk','policy_id').first()
    programmes=programme_snapshot(now)
    flags={key:getattr(settings,key,False) for key in ('CW_M14_FINANCIAL_CORE_ENABLED','CW_M13_PERSONAL_POLICY_ENABLED','CW_STUDENT_WITHDRAWALS_ENABLED','CW_STUDENT_CASH_REFERRALS')}
    from .remote_content_m11_r35 import revision as remote_revision
    material=digest({'remote_revision':remote_revision(),'policy':row.pk if row else None,'configuration':config,'local':local,
        'providers':providers,'minimum':minimum,'personal':personal,'programmes':programmes,'flags':flags})
    # Public browser checks cannot be used to brute-force a predictable policy hash.
    return salted_hmac('campuswalk.m09.revision.r33',material,algorithm='sha256').hexdigest()


@never_cache
@require_GET
def browser_revision(request):
    return JsonResponse({'revision':revision()})


class PolicyRevisionThrottle(UserRateThrottle):
    # Separate from normal 200/hour account traffic. Two visible billing
    # observers at 15-second intervals plus transition checks stay below this.
    scope='m09_policy_revision'
    rate='900/hour'


@never_cache
@api_view(['GET'])
@permission_classes([IsAuthenticated])
@throttle_classes([PolicyRevisionThrottle])
def account_revision(request):
    from .business_m09 import verified_student, designated_ambassador
    if not verified_student(request.user):return Response(status=403)
    return Response({'revision':revision(),'account_id':str(request.user.pk),'ambassador_designated':designated_ambassador(request.user)})


def assert_minimum_current(minimum):
    """Only NEW reservations use this guard; existing reservations stay frozen."""
    _,config=resolve()
    if minimum!=config['minimum_payout_kobo']:
        raise ValueError('Withdrawal policy activation is out of sync; new requests held')


def assert_programme_current(activation, programme, at=None):
    """Validate the selected programme against policy at the event, not today."""
    if activation is None:return None
    _,config=resolve(at)
    if programme_values(activation.policy.configuration,programme)!=programme_values(config,programme):
        raise ValueError('Financial programme activation differs from effective event policy; review required')
    return activation


def programme_ready(programme, at=None):
    from .financial_core_m14 import activation_for
    try:return assert_programme_current(activation_for(programme,at),programme,at) is not None
    except ValueError:return False


def assert_ordinary_binding_current(activation):
    if activation is not None:
        return assert_programme_current(activation,'personal_ledger')
    return None


class BrowserPolicyRevisionMiddleware:
    """Capture the revision BEFORE a financial HTML view computes its values."""
    names=frozenset(('cw_home','cw_join','cw_join_login','cw_join_verify','cw_resend_verification','cw_welcome','cw_billing','cw_test_renewal_m01','cw_live_renewal_m01',
        'cw_owner_business_m09','cw_student_ambassador_m12','cw_owner_dashboard_m16',
        'campus_owner_dashboard','cw_owner_commerce_m01','cw_owner_withdrawals_m01',
        'cw_owner_sponsorship_m05','cw_owner_r12','cw_privacy_policy','cw_terms_of_service',
        'cw_remote_legal_r12','cw_account_deletion','cw_owner_domain056','cw_owner_finance'))
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        if getattr(request,'m09_render_revision',None):add_never_cache_headers(response)
        return response
    def process_view(self,request,view_func,view_args,view_kwargs):
        match=request.resolver_match
        if match and match.url_name in self.names:
            request.m09_render_revision=revision()
