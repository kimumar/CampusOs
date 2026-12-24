"""Commercial Paystack checkout, provider readback and bank-settled funding.
A successful charge is not bank cash, subscription access, or delivery permission.
The durable intent precedes provider calls. An ambiguous initialization never
starts a second charge/reference; verify or reconcile it manually.
"""
from uuid import uuid4
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent
from cwic.services import record_event
from . import campaigns_r64 as svc
from . import campaign_finance_r65 as finance
from .paystack_service import checkout_configured, initialize, verify
from .campaign_checkout_rules_r66 import email_digest, receipt
from .provider_rules056 import checkout_url

INTENT='finance.campaign_checkout_intent_r66'
URL='finance.campaign_checkout_url_r66'
VERIFIED='finance.campaign_checkout_verified_r66'


def enabled():
    from .group_f_r75 import activation_ready
    from .payment_control_r176 import allows
    return bool(allows('paystack') and allows('website') and activation_ready() and not settings.DEBUG and getattr(settings,'CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED',False) and getattr(settings,'CW_M15_COMMERCIAL_POSTING_ENABLED',False) and checkout_configured() and getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'))


def intent(identity):return DomainEvent.objects.filter(key='r66-campaign-checkout:'+identity,kind=INTENT).first()

def verified(identity):return DomainEvent.objects.filter(key='r66-campaign-verified:'+identity,kind=VERIFIED).first()


def billing(identity):
    c=svc.latest('campaign',identity);invoice=finance.contract(identity)
    if not c:raise ValueError('Unknown campaign')
    if c.payload.get('agreement'):
        from types import SimpleNamespace
        from .models import CommercialAgreementM15
        from .commercial_advance_r66 import bound
        a=CommercialAgreementM15.objects.get(pk=c.payload['agreement'])
        if invoice or bound(a.pk).payload['identity']!=identity or a.amount_kobo!=c.payload['terms']['amount_kobo']:raise ValueError('Conflicting M15 billing binding')
        invoice=SimpleNamespace(pk=a.pk,payload={'campaign':identity,'partner':c.payload['partner'],'total_kobo':a.amount_kobo,'route':'m15'})
    if not invoice:raise ValueError('Signed invoice required')
    from .university_ad_pricing_m27a import validate_invoice
    validate_invoice(c.payload,invoice.payload)
    return c,invoice


def _bound(identity,actor,owner=False):
    if owner:
        from .commercial_collection_m15 import gate
        gate(actor)
    else:svc.student_account(actor)
    c,invoice=billing(identity)
    if (not owner and c.payload['partner']!=str(actor.pk)) or invoice.payload['partner']!=c.payload['partner']:raise PermissionError('Account-owned invoice required')
    return c,invoice


def start(actor,identity,callback_url):
    from .group_f_r75 import privacy_ready
    if not enabled() or not privacy_ready(actor):raise ValueError('Commercial checkout unavailable or current terms not acknowledged')
    from urllib.parse import urlsplit
    callback=urlsplit(callback_url)
    if callback.scheme!='https' or not callback.hostname or callback.username or callback.password or callback.fragment or callback.query or callback.path!='/commercial/':raise ValueError('Secure commercial callback required')
    with transaction.atomic():
        svc.lock();c,invoice=_bound(identity,actor)
        from .commercial_availability_m27c import require_sale
        require_sale(c.payload['terms']['kind'])
        from .university_ad_pricing_m27a import require_sellable
        require_sellable(c.payload)
        partner=svc.partner(actor)
        if not partner or partner.payload['state']!='approved' or c.payload['state']!='approved' or c.payload.get('published_at') or parse_datetime(c.payload['ends_at'])<=timezone.now():raise ValueError('Approved live contract required')
        if c.payload['terms']['kind']=='employer':
            from .employer_publication_r74 import require_campaign
            from .recruitment_delivery_r74 import enabled as recruitment_enabled
            if not recruitment_enabled():raise ValueError('Recruitment release not enabled')
            require_campaign(c.payload)
        _,collected,returned=svc.funding(c.payload)
        if collected or returned:raise ValueError('Checkout requires an unpaid invoice')
        from .opay_checkout_m51a import commercial_receipt
        sandbox_receipt=commercial_receipt(actor,identity)
        if sandbox_receipt and sandbox_receipt.state!='verified':
            raise ValueError('Resolve the existing sandbox checkout before using live payment')
        old=intent(identity)
        if old:
            if old.payload.get('provider','paystack')!='paystack':raise ValueError('Existing checkout must be reconciled with its original provider')
            link=DomainEvent.objects.filter(key='r66-campaign-url:'+identity,kind=URL).first()
            if verified(identity) or not link or link.payload['reference']!=old.payload['reference'] or not checkout_url(link.payload['url']):raise ValueError('Existing checkout requires verification; no second charge')
            return link.payload['url']
        ref='cwc_'+uuid4().hex
        record_event(key='r66-campaign-checkout:'+identity,kind=INTENT,payload={'campaign':identity,'invoice':invoice.pk,'route':invoice.payload.get('route','direct'),'reference':ref,'amount_kobo':invoice.payload['total_kobo'],'email_digest':email_digest(actor.email)})
    # External failure leaves the exact reference reserved. Do not repeat initialization.
    url=initialize(actor.email,invoice.payload['total_kobo'],ref,callback_url)
    with transaction.atomic():
        svc.lock();record_event(key='r66-campaign-url:'+identity,kind=URL,payload={'reference':ref,'url':url})
    return url


def confirm(actor,identity,*,owner=False,authorize_commit=None):
    existing=intent(identity)
    if existing and existing.payload.get('provider')=='opay':
        from .opay_commercial_live_m51a import reconcile
        return reconcile(identity,actor=actor,owner=owner,authorize_commit=authorize_commit)
    if not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):raise ValueError('Live provider verification unavailable')
    c,invoice=_bound(identity,actor,owner);old=intent(identity)
    if not old or old.payload['invoice']!=invoice.pk or old.payload.get('route','direct')!=invoice.payload.get('route','direct'):raise ValueError('No bound checkout')
    p=old.payload
    data=receipt(verify(p['reference']),p['reference'],p['amount_kobo'],p['email_digest'],old.created_at,timezone.now())
    with transaction.atomic():
        if owner:
            from .business_m09 import owner as require_owner
            require_owner(actor,lock=True)
            if authorize_commit is not None:authorize_commit()
        svc.lock();_,current=_bound(identity,actor,owner)
        if current.pk!=invoice.pk or p['amount_kobo']!=current.payload['total_kobo']:raise ValueError('Invoice changed')
        if DomainEvent.objects.filter(kind=VERIFIED,payload__provider_id=data['provider_id']).exclude(key='r66-campaign-verified:'+identity).exists():raise ValueError('Provider transaction already allocated')
        from .commerce_m01 import claim_paystack_identity
        claim_paystack_identity(domain='live',provider_id=data['provider_id'],reference=p['reference'],amount_kobo=p['amount_kobo'],account=current.payload['partner'])
        return record_event(key='r66-campaign-verified:'+identity,kind=VERIFIED,payload={**data,'campaign':identity,'invoice':invoice.pk,**({'route':'m15'} if invoice.payload.get('route')=='m15' else {})})


def settlement_data(invoice, *, allow_opay=False, grouped_opay=False):
    identity=invoice.payload['campaign'];i=intent(identity);v=verified(identity)
    if grouped_opay:
        if not i or i.payload.get('provider')!='opay':raise ValueError('Grouped OPay requires exclusive OPay invoices')
        from .opay_grouped_r350 import receipt
        return receipt(invoice)
    if i and i.payload.get('provider')=='opay':
        if not allow_opay:raise ValueError('OPay requires the reviewed single-credit route')
        from .opay_bank_m51a import settlement_data as reviewed
        return reviewed(invoice)
    if not i or not v or i.payload.get('route','direct')!=invoice.payload.get('route','direct') or v.payload.get('route','direct')!=invoice.payload.get('route','direct') or i.payload['invoice']!=invoice.pk or v.payload['invoice']!=invoice.pk or v.payload['reference']!=i.payload['reference'] or v.payload['gross_kobo']!=invoice.payload['total_kobo'] or i.payload['amount_kobo']!=invoice.payload['total_kobo']:raise ValueError('Independent verified provider receipt required')
    return v.payload


def verified_reference(reference):
    rows=list(DomainEvent.objects.filter(kind=VERIFIED,payload__reference=reference)[:2])
    if len(rows)>1:raise ValueError('Commercial provider reference conflict')
    if not rows:return None
    row=rows[0];_,invoice=billing(row.payload['campaign'])
    if not invoice or settlement_data(invoice)!=row.payload:raise ValueError('Commercial provider invoice conflict')
    return row


def confirm_signed_charge(reference):
    """Webhook caller has already verified HMAC. Still independently read back the charge."""
    from .models import StudentUser
    from cwic.provider_rules055l import COMMERCIAL_REF
    if not COMMERCIAL_REF.fullmatch(reference) or not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):return False
    rows=list(DomainEvent.objects.filter(kind=INTENT,payload__reference=reference)[:2])
    if not rows:return False
    if len(rows)!=1:raise ValueError('Commercial checkout reference conflict')
    row=rows[0];c=svc.latest('campaign',row.payload['campaign'])
    if not c:raise ValueError('Unknown commercial campaign')
    actor=StudentUser.objects.get(pk=c.payload['partner'])
    confirm(actor,row.payload['campaign']);return True


def provider_hold(identity):
    """Block unknown or unresolved cases. A reconciled reversal or reviewed no-loss case can clear only its own hold."""
    from cwic.models import ProviderCase055l
    from django.core.exceptions import ObjectDoesNotExist
    from .campaign_case_clearance_r68 import cleared
    def resolved(case):
        if case.snapshot.get('commercial_campaign')!=identity:return False
        if case.snapshot.get('status')=='failed' and case.status=='review':return True
        try:
            if cleared(case):return True
            if case.status!='recorded':return False
            _,invoice=billing(identity)
            if invoice.payload.get('route')=='m15':
                from .commercial_reversal_r68 import KIND,validate
                from .models import CommercialAgreementM15
                from .commercial_advance_r66 import state
                a=CommercialAgreementM15.objects.get(pk=invoice.pk);state(a)
                from .grouped_reversal_r72 import case_parts
                from .split_case_rules_r74 import remaining
                for entry in DomainEvent.objects.filter(kind=KIND,payload__case=case.pk):validate(entry,a)
                if remaining(case.snapshot['amount_kobo'],case_parts(case)):return False
            else:
                from .campaign_reversals_r67 import validate_posting
                finance.reconcile(invoice)
                from .split_case_rules_r74 import remaining
                rows=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__provider_case=case.pk))
                for entry in rows:validate_posting(invoice,entry)
                if remaining(case.snapshot['amount_kobo'],[(x.pk,x.payload['amount_kobo']) for x in rows]):return False
            return True
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist):return False
    row=intent(identity)
    if row and row.payload.get('provider')=='opay':return True  # Bank/fee and reversal contract not yet accepted.
    cases=ProviderCase055l.objects.filter(snapshot__commercial_campaign=identity)
    if any(not resolved(case) for case in cases):return True
    if not row:return False
    for lookup in ProviderCase055l.objects.filter(kind='refund_lookup',provider_id=row.payload['reference']):
        if lookup.status!='expanded':return True
        ids=lookup.snapshot.get('refund_ids',[])
        children=list(ProviderCase055l.objects.filter(kind='refund',provider_id__in=[str(i) for i in ids]))
        if not ids or len(children)!=len(ids) or any(not resolved(child) for child in children):return True
    return False
