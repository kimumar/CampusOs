"""Opt-in once-per-UTC-day authenticated readback. Does not renew attestations.
Never requests a paid upgrade or creates additional spending authority.
"""
import json
import os
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from django.db import transaction
from django.utils import timezone
from .infra_readback_rules_r119 import tavily_remaining, reduced_monthly
from .provider_credit_rules_r94 import window
from .provider_credit_r94 import reserve, CreditDenied
from .infra_reservation_r97 import lock_gate
from .models import ProviderCreditMonthR94, ProviderObservationR96

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Usage redirects forbidden')


def refresh_tavily():
    from cwic.models import DomainEvent
    from cwic.source_admission_r97 import source_admission
    from cwic.bounded_read_r97 import bounded_read
    from .worker_run056y import checkpoint, WorkerStop
    # Owner must confirm this endpoint is included without extra charge for
    # their actual account; reserve a normal attempt as a conservative bound.
    secret = os.environ.get('TAVILY_API_KEY', '').strip()
    if os.environ.get('CW_TAVILY_USAGE_READBACK_APPROVED') != '1' or not secret:
        return {'state':'manual_evidence_required'}
    def observation(row):
        return ProviderObservationR96.objects.filter(allowance=row).order_by('-pk').values_list('pk',flat=True).first()
    now=timezone.now(); month, day=window(now)
    with transaction.atomic():
        lock_gate()
        row=ProviderCreditMonthR94.objects.filter(provider='tavily',month=month,enabled=True).first()
        if row is None:return {'state':'no_current_allowance'}
        # Attempt receipt committed before I/O. No repeated uncertain readback.
        event, created=DomainEvent.objects.get_or_create(key=f'infra-tavily-readback:{day.isoformat()}',defaults={'kind':'infra.usage_readback','payload':{'state':'started','day':day.isoformat()}})
        if not created:return {'state':'already_attempted'}
        original=(row.pk,row.approved_by_id,row.evidence,row.monthly_limit,row.daily_limit,row.consumed,observation(row))
    result={'state':'review_required'}
    try:
        with source_admission('api.tavily.com',check_budget=False,resource_lane=None) as check:
            reserve('tavily')
            check()
            if window(timezone.now())!=(month,day):raise ValueError('Usage window changed')
            req=Request('https://api.tavily.com/usage',headers={'Authorization':'Bearer '+secret,'Accept':'application/json','Accept-Encoding':'identity'})
            from cwic.optional_transport_r123 import BoundedHTTPSHandler,reserve_request
            reserve_request(check,req)
            with build_opener(ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler()).open(req,timeout=8) as response:
                data=json.loads(bounded_read(response,16384,check,deadline_seconds=10))
        remaining, no_paygo=tavily_remaining(data)
        checkpoint()
        with transaction.atomic():
            lock_gate()
            current=ProviderCreditMonthR94.objects.filter(pk=original[0],month=month,enabled=True).first()
            if (window(timezone.now())[0]!=month or current is None or
                (current.approved_by_id,current.evidence,current.monthly_limit,current.daily_limit)!=original[1:5] or observation(current)!=original[6]):
                result={'state':'authorization_changed'}
            else:
                limit=reduced_monthly(current.monthly_limit,original[5],remaining)
                # Never alter the original owner observation, its expiry or any
                # consumed counters. Reduce the cap only; disable on PAYG risk.
                if not no_paygo or limit<=current.consumed:
                    current.enabled=False
                elif limit>0:
                    current.monthly_limit=limit;current.daily_limit=min(current.daily_limit,limit)
                current.save(update_fields=['enabled','monthly_limit','daily_limit'])
                result={'state':'observed' if current.enabled else 'disabled_by_usage','remaining_credits':remaining,'no_paygo_reported':no_paygo,'effective_limit':current.monthly_limit}
    except WorkerStop:
        raise
    except CreditDenied:
        result={'state':'budget_denied'}
    except Exception:
        # Never store exceptions, response bodies, credentials or provider URL parameters.
        result={'state':'review_required'}
    DomainEvent.objects.get_or_create(key=f'infra-tavily-result:{day.isoformat()}',defaults={'kind':'infra.usage_readback_result','payload':{**result,'day':day.isoformat()}})
    return result
